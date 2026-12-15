"""Pipe one official-service request over an existing, host-pinned SSH connection.

No remote installation, no sessions or tokens on disk. Configuration belongs to
the user and is neither part of a content package nor read from article inputs.
"""
from pathlib import Path
import json, os, re, shlex, subprocess, sys, base64

def command(config, request):
    acct=config['account']
    if not isinstance(acct,str) or not acct.strip() or request.get('account')!=acct:
        raise ValueError("account")
    host=config['destination']
    if not re.fullmatch(r'(?:[a-zA-Z0-9_][\w.-]*@)?[a-zA-Z0-9][a-zA-Z0-9._-]*',host):
        raise ValueError("destination")
    port=int(config.get('port',22))
    if not 1<=port<=65535:raise ValueError('port')
    def userfile(name):
        p=Path(config[name]).expanduser()
        if not p.is_absolute() or not p.is_file():raise ValueError(name)
        return str(p.resolve())
    flags=['ssh','-T','-p',str(port),'-o','BatchMode=yes','-o','IdentitiesOnly=yes',
           '-o','StrictHostKeyChecking=yes','-o','ForwardAgent=no','-o','ClearAllForwardings=yes',
           '-o','ConnectTimeout=10','-o','UserKnownHostsFile="'+userfile('known_hosts').replace('\\','/')+'"',
           '-i',userfile('identity'),host]
    var={'MOTUO_ACCOUNT':acct}
    if config.get('remote_credential_file'):
        var['MOTUO_CREDENTIAL_FILE']=config['remote_credential_file']
    # Only the local reviewed service source travels as code. Its standard input
    # is exclusively the JSON protocol. Never pass article content on argv.
    src=Path(__file__).with_name('official_service.py').read_bytes()
    code='import base64;exec(compile(base64.b64decode("'+base64.b64encode(src).decode('ascii')+'"),"official_service.py","exec"))'
    remote=' '.join(k+'='+shlex.quote(v) for k,v in var.items())+' python3 -B -X utf8 -c '+shlex.quote(code)
    return flags+[remote]

def main():
    p=Path(os.environ.get('MOTUO_SSH_CONFIG',str(Path.home()/'.codex'/'motuo-private'/'ssh.json')))
    config=json.loads(p.read_text('utf-8-sig'))
    data=sys.stdin.buffer.read(16*1024*1024+1)
    if len(data)>16*1024*1024:raise ValueError('size')
    req=json.loads(data)
    if req.get('op') not in ('draft/get','draft/batchget','gif/get') and (req.get('mode')!='save' or not req.get('issue_id') or req.get('issue_id')!=req.get('confirmed_issue')):
        raise ValueError('operation')
    result=subprocess.run(command(config,req),input=data,capture_output=True,timeout=135)
    if result.returncode:raise ValueError('transport')
    obj=json.loads(result.stdout)
    if not isinstance(obj.get('ok'),bool):raise ValueError('protocol')
    sys.stdout.buffer.write(result.stdout)

if __name__=='__main__':
    try:main()
    except Exception:
        print('{"ok":false,"error":"bridge_unavailable"}')
        sys.exit(1)
