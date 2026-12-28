import os, json, re, time, hashlib, secrets, threading
from urllib.request import Request, urlopen
from urllib.parse import urlencode
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from contextlib import contextmanager

def env(key):
    v=os.getenv(key,'').strip()
    if not v: raise RuntimeError('Falta configurar '+key)
    return v

def check(ok, msg):
    if not ok: raise RuntimeError(msg)

def api(url, body=None, token='', method=None, form=False):
    headers={}
    if token: headers['Authorization']='Bearer '+token
    if body is not None:
        headers['Content-Type']='application/x-www-form-urlencoded' if form else 'application/json'
        body=(urlencode(body) if form else json.dumps(body)).encode()
    with urlopen(Request(url,body,headers,method=method),timeout=25) as r:
        return json.load(r)

class Drive:
    base='https://www.googleapis.com/drive/v3/files'
    def __init__(self):
        self.folder=env('PASTA_ID')
        check(re.fullmatch('[a-zA-Z0-9_-]+',self.folder),'Use apenas o ID da pasta')
        self.token=api('https://oauth2.googleapis.com/token',dict(client_id=env('GOOGLE_ID'),
            client_secret=env('GOOGLE_SECRET'),refresh_token=env('GOOGLE_REFRESH'),grant_type='refresh_token'),form=True)['access_token']
    def videos(self):
        params=dict(q=f"'{self.folder}' in parents and trashed=false and mimeType='video/mp4'",
                    fields='nextPageToken,files(id,name,size,md5Checksum,description,version)',orderBy='createdTime',pageSize=100)
        while True:
            data=api(self.base+'?'+urlencode(params),token=self.token)
            yield from data.get('files',[])
            if not data.get('nextPageToken'): break
            params['pageToken']=data['nextPageToken']
    def item(self,name):
        check(name in ('Capa.png','Legendas.txt'),'Nome inválido')
        params=dict(q=f"'{self.folder}' in parents and trashed=false and name='{name}'",
                    fields='nextPageToken,files(id,name,size,md5Checksum)',pageSize=2)
        data=api(self.base+'?'+urlencode(params),token=self.token)
        entries=data.get('files',[])
        check(len(entries)==1 and not data.get('nextPageToken') and 'md5Checksum' in entries[0],
              'Coloque exatamente um arquivo comum '+name+' na pasta')
        return entries[0]
    def download(self,f):
        size=int(f['size'])
        check(0<size<=100*1024**2,'Limite do piloto de 100 MiB')
        req=Request(self.base+'/'+f['id']+'?alt=media',headers={'Authorization':'Bearer '+self.token})
        with urlopen(req,timeout=90) as r: video=r.read(size+1)
        check(len(video)==size and hashlib.md5(video).hexdigest()==f['md5Checksum'],'Conteúdo alterado no Drive')
        return video
    def archive(self,f):
        url=self.base+'/'+f['id']
        fresh=api(url+'?fields=md5Checksum,version,parents,trashed',token=self.token)
        check(self.folder in fresh.get('parents',[]) and not fresh['trashed'] and
              all(fresh[k]==f[k] for k in ('version','md5Checksum')),'Arquivo alterado. Limpeza suspensa')
        target=os.getenv('PUBLICADOS_ID','').strip()
        if target:
            check(target!=self.folder and re.fullmatch('[a-zA-Z0-9_-]+',target),'Confira PUBLICADOS_ID')
            query=urlencode(dict(addParents=target,removeParents=self.folder,fields='parents'))
            check(target in api(url+'?'+query,{},self.token,'PATCH')['parents'],'Confira pasta Publicados')
            return
        raise RuntimeError('Falta PUBLICADOS_ID')

@contextmanager
def bridge(video,name):
    # URL aleatória disponível só durante a transferência. Nenhum índice, log ou token do Drive.
    path='/'+secrets.token_urlsafe(32)+'/'+name
    host=env('RAILWAY_PUBLIC_DOMAIN')
    check(re.fullmatch('[a-zA-Z0-9.-]+',host),'Domínio inválido')
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args): pass
        def do_HEAD(self): self.do_GET()
        def do_GET(self):
            if self.path!=path: return self.send_error(404)
            self.send_response(200)
            self.send_header('Content-Type','image/png' if name.endswith('.png') else 'video/mp4')
            self.send_header('Content-Length',str(len(video)))
            self.send_header('Cache-Control','no-store')
            self.end_headers()
            if name!='teste.mp4': print('Acesso à URL temporária',self.command)
            if self.command=='GET': self.wfile.write(video)
    with ThreadingHTTPServer(('',int(os.getenv('PORT','8080'))),Handler) as server:
        threading.Thread(target=server.serve_forever,daemon=True).start()
        try: yield 'https://'+host+path
        finally: server.shutdown()

def probe():
    # Verifica a rota com bytes aleatórios antes de gastar minutos de Android.
    sample=secrets.token_bytes(32)
    with bridge(sample,'teste.mp4') as url:
        for i in range(3):
            detail='conteúdo divergente'
            try:
                with urlopen(url,timeout=7) as reply:
                    if reply.read(33)==sample:
                        print('Domínio Railway acessível. Teste de download OK.')
                        return
            except OSError as e:
                detail='HTTP '+str(getattr(e,'code','indisponível'))
            if i<2: time.sleep(2)
        raise RuntimeError('Teste do domínio falhou ('+detail+'). Confira domínio e porta 8080. Celular não iniciado.')

def failure(op,r,values):
    msg=str(r.get('msg') or r.get('message') or 'sem mensagem')
    for secret in list(values.values())+[os.getenv(k) for k in ('PG_ID','PG_KEY','PHONE_ID','GOOGLE_REFRESH','GOOGLE_SECRET')]:
        if secret: msg=msg.replace(str(secret),'[oculto]')
    msg=re.sub(r'https?://\S+|[\w.+-]+@[\w.-]+|[\w-]{22,}|\d{6,}','[oculto]',msg)
    rid=str(r.get('requestId',''))
    if not re.fullmatch('[a-zA-Z0-9_-]{1,80}',rid): rid='indisponível'
    return 'PhoneGrid '+op+' código '+str(r.get('code'))+' | '+ ' '.join(msg.split())[:160]+' | requestId '+rid

class Phone:
    base='https://api.phonegrid.com'
    def __init__(self):
        self.id=int(env('PHONE_ID'))
        r=api(self.base+'/oauth2/token',dict(client_id=env('PG_ID'),client_secret=env('PG_KEY'),grant_type='client_credentials'))
        check(r.get('code')==0,'PhoneGrid recusou autenticação')
        self.token=r['data']['access_token']
    def call(self,op,**data):
        r=api(self.base+'/cloudphone/'+op,{'id':self.id,**data},self.token)
        if r.get('code')!=0: raise RuntimeError(failure(op,r,data))
        return r.get('data')
    def shell(self,cmd):
        return (self.call('exeCommand',command=cmd) or '').strip()
    @contextmanager
    def session(self):
        info=self.call('info')
        check(str(info.get('envStatus'))=='2','Celular ocupado ou estado desconhecido. Esperado envStatus 2')
        if os.getenv('MODO') in ('galeria','previa','publicar'): probe()
        try:
            self.call('powerOn')
            for _ in range(20):
                time.sleep(4)
                try:
                    if self.shell('getprop sys.boot_completed')=='1': break
                except (RuntimeError,OSError): pass
            else: raise RuntimeError('Android indisponível')
            yield
        finally:
            for i in range(3):
                try:
                    self.call('powerOff')
                    print('Desligamento solicitado ao PhoneGrid.')
                    break
                except Exception:
                    if i==2: raise RuntimeError('URGENTE confira o desligamento no PhoneGrid')
                    time.sleep(2)
            if os.getenv("MODO") in ("galeria","previa","publicar"): self.confirm_off()
    def confirm_off(self):
        for _ in range(5):
            time.sleep(2)
            try:
                if str(self.call('info').get('envStatus'))=='2':
                    print('Desligamento confirmado. envStatus 2')
                    break
            except Exception: pass
        else: print('ATENÇÃO desligamento não confirmado. Confira agora no PhoneGrid.')
    def transfer(self,video,name,digest):
        check(re.fullmatch(r'meme_[a-f0-9]{16}\.(mp4|png)',name),'Nome inválido')
        image=name.endswith('.png')
        folder='/Download'
        base='content://media/external/'+('images' if image else 'video')+'/media'
        path='/sdcard'+folder+'/'+name
        if not image: self.path=path
        with bridge(video,name) as url:
            print('Enviando para /Download',len(video),'bytes')
            result=self.call('uploadFile',id=str(self.id),url=url,uploadDest=folder)
            if isinstance(result,dict):
                check(str(result.get('status'))!='2','PhoneGrid informou falha de transferência (status 2)')
            print('Solicitação aceita. Conferindo arquivo no Android.')
            for _ in range(24):
                time.sleep(4)
                if self.shell('md5sum '+path+' 2>/dev/null || true').startswith(digest+' '): break
            else: raise RuntimeError('Transferência sem confirmação no Android')
        self.shell('am broadcast -a android.intent.action.MEDIA_SCANNER_SCAN_FILE -d file://'+path)
        for _ in range(8):
            time.sleep(2)
            out=self.shell('content query --uri '+base+' --projection _id:_display_name --where "_display_name=\''+name+'\'"')
            rows=re.findall(r'\b_id=(\d+)\b',out)
            if len(rows)==1 and name in out: return base+'/'+rows[0]
        raise RuntimeError('Galeria não reconheceu o arquivo')
    def clean(self,uri,digest,name=None):
        if name:
            check(re.fullmatch(r'meme_[a-f0-9]{16}\.png',name),'Capa inválida')
            self.path='/sdcard/Download/'+name
        kind='images' if name else 'video'

        check(self.shell('md5sum '+self.path).startswith(digest+' '),'Vídeo local mudou')
        check(re.fullmatch('content://media/external/'+kind+'/media/[0-9]+',uri),'URI inválida')
        check(self.path.split('/')[-1] in self.shell('content query --uri '+uri+' --projection _display_name'),'Galeria mudou')
        self.shell('content delete --uri '+uri)
        check(self.shell('test ! -e '+self.path+' && echo ok')=='ok','Confira a limpeza local')
