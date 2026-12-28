import os, json, re, time, hashlib
from urllib.request import Request, urlopen
from urllib.parse import urlencode
from urllib.parse import urlsplit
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
        started=time.monotonic()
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
            print("Tempo entre pedido de início e verificação final (s)",round(time.monotonic()-started,1))
    def confirm_off(self):
        for _ in range(5):
            time.sleep(2)
            try:
                if str(self.call('info').get('envStatus'))=='2':
                    print('Desligamento confirmado. envStatus 2')
                    break
            except Exception: pass
        else: print('ATENÇÃO desligamento não confirmado. Confira agora no PhoneGrid.')
    def stage(self,video,name):
        check(re.fullmatch(r'meme_[a-f0-9]{16}\.(mp4|png)',name),'Nome inválido')
        print('Android pronto. Solicitando URL temporária ao PhoneGrid.')
        result=self.call('uploadUrl',fileName=name)
        url=(result or {}).get('presignedUrl','')
        parsed=urlsplit(url)
        check(parsed.scheme=='https' and parsed.hostname and not parsed.username,'URL de envio ausente ou inválida')
        kind='image/png' if name.endswith('.png') else 'video/mp4'
        try:
            with urlopen(Request(url,data=video,headers={'Content-Type':kind},method='PUT'),timeout=100) as response:
                check(200<=response.status<300,'Falha no envio temporário')
        except OSError as error:
            raise RuntimeError('Falha no PUT temporário. HTTP '+str(getattr(error,'code','indisponível'))) from None
        if not hasattr(self,'staged'): self.staged={}
        self.staged[name]=url
        print('Envio temporário concluído.',len(video),'bytes')
    def transfer(self,video,name,digest):
        check(re.fullmatch(r'meme_[a-f0-9]{16}\.(mp4|png)',name),'Nome inválido')
        image=name.endswith('.png')
        folder='/Download'
        base='content://media/external/'+('images' if image else 'video')+'/media'
        path='/sdcard'+folder+'/'+name
        if not image: self.path=path
        url=self.staged.pop(name)
        print('Enviando para /Download',len(video),'bytes')
        result=self.call('uploadFile',id=str(self.id),url=url,uploadDest=folder)
        if isinstance(result,dict):
            check(str(result.get('status'))!='2','PhoneGrid informou falha de transferência (status 2)')
        print('Solicitação aceita. Conferindo arquivo no Android.')
        for _ in range(24):
            time.sleep(4)
            if self.shell('md5sum '+path+' 2>/dev/null || true').startswith(digest+' '): break
        else: raise RuntimeError('Transferência sem confirmação no Android')
        print('Arquivo recebido e conferido no Android.')
        return self.gallery(name,digest)

    def reuse(self,name,digest):
        check(re.fullmatch(r'meme_[a-f0-9]{16}\.mp4',name),'Nome de teste inválido')
        self.path='/sdcard/Download/'+name
        out=self.shell('md5sum '+self.path+' 2>/dev/null || true')
        check(out.startswith(digest+' '),'Cópia ausente ou diferente do MP4 do Drive. Nenhum reenvio.')
        print('Cópia anterior conferida. Sem novo envio.')
        return self.gallery(name,digest)

    def gallery(self,name,digest):
        check(re.fullmatch(r'meme_[a-f0-9]{16}\.(mp4|png)',name),'Nome inválido')
        path='/storage/emulated/0/Download/'+name
        kind='images' if name.endswith('.png') else 'video'
        root='content://media/external/'
        base=root+kind+'/media'
        def query(collection):
            # Filtra no aparelho para não registrar dados dos outros arquivos.
            out=self.shell('content query --uri '+collection+' --projection _id:_display_name 2>&1 | grep -iF -e '+name+' -e Exception -e "Error while" -e "Permission Denial" || true')
            if re.search('exception|permission denial|error while',out,re.I):
                print('Consulta recusada ou indisponível em',collection.rsplit('/',1)[-1])
            ids=set()
            for line in out.splitlines():
                if not re.search(r'_display_name\s*=\s*'+re.escape(name)+r'(?=,|\s*$)',line): continue
                match=re.search(r'\b_id\s*=\s*(\d+)\b',line)
                if match: ids.add(match[1])
            check(len(ids)<=1,'Mais de um registro para o mesmo nome. Confira a galeria.')
            return next(iter(ids),None)
        for i in range(3):
            if i==1:
                print('Solicitando indexação pelo caminho completo.')
                self.shell('am broadcast -a android.intent.action.MEDIA_SCANNER_SCAN_FILE -d file://'+path)
                time.sleep(2)
            if i==2:
                print('Tentando varredura individual pelo MediaStore.')
                try: self.shell('content call --uri content://media --method scan_file --arg '+path+' 2>&1 || true')
                except RuntimeError: print('Varredura individual indisponível.')
                time.sleep(3)
            row=query(base)
            if row:
                uri=base+'/'+row
                verified=self.shell('content read --uri '+uri+' 2>/dev/null | md5sum')
                if verified.startswith(digest+' '):
                    print('Registro de mídia confirmado por conteúdo.')
                    return uri
                details=self.shell('content query --uri '+uri+' --projection _data')
                if re.search(r'_data='+re.escape(path)+r'(?=,|\s*$)',details): return uri
                raise RuntimeError('Registro encontrado, mas a leitura e o caminho não confirmaram o arquivo.')
        for key in ('downloads','file'):
            print('Registro em '+key, 'encontrado' if query(root+key) else 'ausente ou inacessível')
        raise RuntimeError('Arquivo íntegro no Android, sem registro único na coleção '+kind+'.')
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
