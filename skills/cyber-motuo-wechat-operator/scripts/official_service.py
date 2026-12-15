"""Single-request official WeChat adapter for an already authorized account server.
No browser cookies, CLI secrets, local receipts or publication methods. Python 3.10+.
"""
import base64
import json
import os
import re
import sys
import uuid
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode, urlsplit, parse_qsl
from urllib.request import HTTPRedirectHandler, Request, build_opener

READ = ('draft/get', 'draft/batchget', 'gif/get')
WRITE = ('draft/add', 'draft/update', 'upload/cover', 'upload/inline')
MIB = 1024*1024


class Reject(Exception):
    pass


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def check(condition):
    if not condition:
        raise ValueError('invalid request')


def safe_image_url(url):
    u=urlsplit(url)
    check(u.hostname in ('mmbiz.qpic.cn','mmbiz.qlogo.cn') and not u.username and not u.password and not u.port)
    check(u.scheme in ('http','https') and not u.fragment and all(not re.search('token|secret|signature|cookie|credential|api.?key|^sig$|^key$',k,re.I) for k,v in parse_qsl(u.query)))
    return url


def credentials():
    filename=os.environ.get('MOTUO_CREDENTIAL_FILE')
    if filename:
        settings={}
        for line in Path(filename).read_text('utf-8-sig').splitlines():
            pair=re.split(r'\s*[:=：]\s*|\s+',line.strip(),maxsplit=1)
            if len(pair)==2:settings[pair[0].lower()]=pair[1].strip().strip("\"'")
        return settings['appid'],settings['appsecret']
    return os.environ['WECHAT_APPID'],os.environ['WECHAT_APPSECRET']


def handle(command):
    check(command.get('protocol')==1 and command['account']==os.environ['MOTUO_ACCOUNT'])
    op=command['op']
    check(op in READ+WRITE)
    if op in WRITE:
        check(command.get('mode')=='save' and command.get('issue_id') and command['issue_id']==command.get('confirmed_issue'))
    payload=command['payload']
    opener=build_opener(NoRedirect())
    def gif(url):
        req=Request('https:'+safe_image_url(url).split(':',1)[1])
        with opener.open(req,timeout=30) as response:
            data=response.read(10*MIB+1)
        check(len(data)<=10*MIB)
        return data
    if op=='gif/get':
        data=gif(payload['url'])
        check(data.startswith((b'GIF87a',b'GIF89a')))
        return {'blob':base64.b64encode(data).decode('ascii')}
    def post(name,fields=None,token=None,media=None):
        check(name in ('stable_token','material/add_material','media/uploadimg','draft/get','draft/batchget','draft/add','draft/update'))
        query={'access_token':token} if token else {}
        if media is None:
            data=json.dumps(fields,ensure_ascii=False,separators=(',',':')).encode()
            mime='application/json; charset=utf-8'
        else:
            if name=='material/add_material':query['type']='image'
            extension='png' if media.startswith(b'\x89PNG\r\n\x1a\n') else 'jpg' if media.startswith(b'\xff\xd8\xff') else 'gif' if media.startswith((b'GIF89a',b'GIF87a')) else None
            check(extension)
            b='----'+uuid.uuid4().hex
            mime='multipart/form-data; boundary='+b
            pre=(f'--{b}\r\nContent-Disposition: form-data; name="media"; filename="image.{extension}"\r\n'
                 f'Content-Type: image/{"jpeg" if extension=="jpg" else extension}\r\n\r\n').encode()
            data=pre+media+f'\r\n--{b}--\r\n'.encode()
        url='https://api.weixin.qq.com/cgi-bin/'+name+('?' + urlencode(query) if query else '')
        with opener.open(Request(url,data=data,headers={'Content-Type':mime}),timeout=45) as r:
            result=json.load(r)
        check(isinstance(result,dict))
        if result.get('errcode'):raise Reject(int(result['errcode']))
        return result

    appid,secret=credentials()
    token=post('stable_token',dict(grant_type='client_credential',appid=appid,secret=secret,force_refresh=False))['access_token']
    if op=='draft/batchget':
        offset=payload['offset']
        check(type(offset) is int and offset>=0)
        page=post(op,{'offset':offset,'count':20,'no_content':0},token)
        rows=[]
        for item in page['item']:
            articles=(item.get('content') or {}).get('news_item')
            if not articles:
                articles=post('draft/get',{'media_id':item['media_id']},token)['news_item']
            rows.append({'id':item['media_id'],'titles':[a['title'] for a in articles]})
        return {'total':page['total_count'],'items':rows}
    if op=='draft/get':
        result=post(op,{'media_id':payload['media_id']},token)
        keep={'title','author','digest','content','thumb_media_id','content_source_url','product_info','need_open_comment','only_fans_can_comment'}
        return {'articles':[{k:v for k,v in x.items() if k in keep} for x in result['news_item']]}
    if op in ('draft/add','draft/update'):
        batch=payload['articles'] if op=='draft/add' else [payload['articles']]
        check(isinstance(batch,list) and len(batch)==(3 if op=='draft/add' else 1))
        for a in batch:
            check(a['article_type']=='news' and all(isinstance(a[k],str) and a[k].strip() for k in ('title','digest','author','content','thumb_media_id')))
            check(not set(a)-{'title','author','digest','content','thumb_media_id','article_type','need_open_comment','only_fans_can_comment'})
        if op=='draft/update':
            check(type(payload['index']) is int and 0<=payload['index']<3)
            check(set(payload)=={'index','articles','media_id'})
        else:check(set(payload)=={'articles'})
        result=post(op,payload,token)
        if op=='draft/add':return {'id':result['media_id']}
        check(result.get('errcode')==0)
        return {'updated':True}
    blob=base64.b64decode(payload['blob'],validate=True)
    check(0<len(blob)<=10*MIB)
    if op=='upload/cover':
        check(not blob.startswith(b'GIF'))
        cover=post('material/add_material',token=token,media=blob)
        return {'id':cover['media_id']}
    animated=blob.startswith((b'GIF89a',b'GIF87a'))
    if len(blob)<MIB:
        try:
            uploaded=post('media/uploadimg',token=token,media=blob)
            url=safe_image_url(uploaded['url'])
            if not animated or gif(url).startswith((b'GIF87a',b'GIF89a')):
                return {'url':url}
        except Reject as exc:
            if not animated or exc.args[0] not in (40004,40005,40006,40009,40053,45001):
                raise
    check(animated)
    url=post('material/add_material',token=token,media=blob)['url']
    check(gif(url).startswith((b'GIF87a',b'GIF89a')))
    return {'url':safe_image_url(url)}


def main():
    try:
        data=json.loads(sys.stdin.buffer.read(16*MIB))
        response={'ok':True,'result':handle(data)}
    except Reject as exc:
        response={'ok':False,'wechat_code':exc.args[0]}
    except HTTPError as exc:
        response={'ok':False,'http_code':exc.code}
    except Exception as exc:
        response={'ok':False,'error':type(exc).__name__}
    sys.stdout.buffer.write(json.dumps(response,ensure_ascii=False).encode('utf8'))


if __name__=='__main__':
    main()
