import os, json, re, time, hashlib
from urllib.request import Request, urlopen
from urllib.parse import urlencode
from urllib.parse import urlsplit
from contextlib import contextmanager

from contextvars import ContextVar
from functools import wraps

_clock=ContextVar('phonegrid_clock',default=None)


class _Timeline:
    """Tempos consecutivos no processo local. Não consulta o Android."""
    def __init__(self):
        self.start=self.last=time.perf_counter()
        self.phase='Consulta inicial'
        self.totals={}
        self.reads=[]
        self.failed=None

    def mark(self,name):
        now=time.perf_counter()
        self.totals[self.phase]=self.totals.get(self.phase,0.0)+(now-self.last)
        self.phase=name
        self.last=now

    def report(self,failed):
        end_phase=self.phase
        self.mark(None)
        rows=sorted(self.totals.items(),key=lambda entry:-entry[1])
        lines=[f'TEMPO | {label} | {seconds:.2f} s' for label,seconds in rows]
        if self.reads:
            slow=max(self.reads,key=lambda item:item[1])
            lines.append(f'TEMPO | Leituras de tela ({len(self.reads)}), já incluídas nas etapas | '
                         f'{sum(x[1] for x in self.reads):.2f} s | mais lenta em {slow[0]} ({slow[1]:.2f} s)')
        if failed:
            lines.append('TEMPO | interrupção em '+(self.failed or end_phase))
        lines.append(f'TEMPO | total da sessão | {self.last-self.start:.2f} s')
        print(chr(10).join(lines),flush=True)


def phase(name):
    timer=_clock.get()
    if timer is not None: timer.mark(name)


def measured_session(func):
    @contextmanager
    @wraps(func)
    def run(self):
        timer=_Timeline()
        token=_clock.set(timer)
        failed=True
        try:
            with func(self):
                yield
            failed=False
        finally:
            _clock.reset(token)
            try: timer.report(failed)
            except Exception: pass  # Falha no log nunca muda o resultado da sessão.
    return run


def measured_screen(func):
    @wraps(func)
    def read(*args,**kwargs):
        timer=_clock.get()
        if timer is None: return func(*args,**kwargs)
        start=time.perf_counter()
        try: return func(*args,**kwargs)
        finally: timer.reads.append((timer.phase,time.perf_counter()-start))
    return read


def env(key):
    v=os.getenv(key,'').strip()
    if not v: raise RuntimeError('Falta configurar '+key)
    return v

def check(ok, msg):
    if not ok: raise RuntimeError(msg)

REEL_MODE='publicar_reel'
PLAYER_MODES=('previa',REEL_MODE)

def reel_authorization():
    user=env('PERFIL').lower().lstrip('@')
    check(os.getenv('MODO')==REEL_MODE and re.fullmatch('[a-z0-9._]{1,30}',user)
          and env('AUTORIZAR')=='PUBLICAR @'+user,'Confirme o perfil em AUTORIZAR para publicar_reel')
    check(all(os.getenv(k)=='SIM' for k in ('VIA_DOWNLOADS','VIA_PLAYER','DOCUMENTOS_DIRETO'))
          and os.getenv('LIMPAR','NAO')=='NAO' and os.getenv('IA_TELA','NAO')=='NAO'
          and os.getenv('CAPA')=='PRIMEIRA'
          and re.fullmatch(r'meme_[a-f0-9]{16}\.mp4',os.getenv('REUSAR_MP4','').strip()),
          'publicar_reel exige o MP4 de Downloads conferido, VIA_PLAYER, VIA_DOWNLOADS e DOCUMENTOS_DIRETO '
          'ativos, CAPA=PRIMEIRA, LIMPAR=NAO e IA_TELA=NAO.')
    return user

def api(url, body=None, token='', method=None, form=False, timeout=25):
    headers={}
    if token: headers['Authorization']='Bearer '+token
    if body is not None:
        headers['Content-Type']='application/x-www-form-urlencoded' if form else 'application/json'
        body=(urlencode(body) if form else json.dumps(body)).encode()
    with urlopen(Request(url,body,headers,method=method),timeout=timeout) as r:
        return json.load(r)

class ScreenAdvisor:
    """Uma consulta opcional por prévia, restrita a rótulos de navegação."""
    goals={'reels':'Abrir o editor de Reels do Instagram no menu do player',
           'avancar':'Avançar do editor do vídeo para a tela de legenda'}
    words=set(('abrir open instagram reel reels em do da de para no na o a ao um uma com via '
               'share with on to compartilhar criar create vídeo video clipe clip '
               'avançar avancar next próximo proximo próxima proxima continuar continue '
               'prosseguir avance proceed etapa step tela screen botão button '
               'legenda caption adicionar add editor ir go editar edit').split())

    def __init__(self):
        self.used=False

    def choose(self,goal,labels):
        if (self.used or os.getenv('IA_TELA')!='SIM' or os.getenv('MODO')!='previa'
                or os.getenv('LIMPAR','NAO')!='NAO' or goal not in self.goals):
            return None
        # Descarte o rótulo inteiro se contiver palavras fora do vocabulário da UI.
        safe=[]
        for index,label in enumerate(labels):
            if not 0<len(label)<=70 or not re.fullmatch(r'[a-záéíóúçãõâê ,→>.-]+',label): continue
            words=re.findall(r'[a-záéíóúçãõâê]+',label)
            if not words or not set(words)<=self.words: continue
            if goal=='reels' and not {'reel','reels'}&set(words): continue
            if goal=='avancar' and not set(words)&{'próximo','próxima','proximo','proxima','avançar',
                    'avancar','continuar','prosseguir','next','continue','proceed','avance'}: continue
            if goal=='avancar' and set(words)&{'share','compartilhar','edit','editar'}: continue
            safe.append((index,' '.join(words)))
        if not 1<=len(safe)<=6 or len({s for _,s in safe})!=len(safe): return None
        schema={'type':'object','properties':{'id':{'type':'integer','enum':list(range(len(safe)+1))}},
                'required':['id'],'additionalProperties':False}
        body={'model':'gpt-6-luna','store':False,'max_output_tokens':48,'reasoning':{'effort':'none'},
              'instructions':'Classifique botões de interface. Escolha o único id que cumpre a tarefa. '
                             'Se houver dúvida, risco de publicação ou ambiguidade, use 0.',
              'input':json.dumps({'tarefa':self.goals[goal],
                                  'opcoes':{i:s for i,(_,s) in enumerate(safe,1)}}),
              'text':{'format':{'type':'json_schema','name':'controle','strict':True,'schema':schema}}}
        self.used=True
        print('IA | consulta única da prévia. Etapa',goal,flush=True)
        try:
            result=api('https://api.openai.com/v1/responses',body,env('OPENAI_API_KEY'),timeout=8)
            if result.get('status')!='completed': return None
            parts=[p for m in result['output'] if m.get('type')=='message' for p in m['content']]
            if len(parts)!=1 or parts[0].get('type')!='output_text': return None
            answer=json.loads(parts[0]['text'])
            if not isinstance(answer,dict) or set(answer)!={'id'}: return None
            pick=answer['id']
            if type(pick) is int and 1<=pick<=len(safe): return safe[pick-1][0]
        except (RuntimeError,ValueError,OSError,KeyError,TypeError,AttributeError):
            print('IA | resposta indisponível. Sem nova consulta.')
        return None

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
    def validate_folders(self,target):
        for folder,cap in ((self.folder,'canListChildren'),(target,'canAddChildren')):
            data=api(self.base+'/'+folder+'?fields=mimeType,trashed,capabilities('+cap+')',token=self.token)
            check(data.get('mimeType')=='application/vnd.google-apps.folder' and
                  not data.get('trashed') and data.get('capabilities',{}).get(cap),
                  'Confira as permissões de Pendentes e A conferir')

    def review(self,file_id,digest,version,target):
        check(re.fullmatch('[a-zA-Z0-9_-]+',file_id) and target!=self.folder
              and re.fullmatch('[a-zA-Z0-9_-]+',target),'IDs inválidos')
        url=self.base+'/'+file_id
        fresh=api(url+'?fields=md5Checksum,version,parents,trashed,mimeType',token=self.token)
        check(not fresh['trashed'] and fresh.get('mimeType')=='video/mp4'
              and fresh.get('md5Checksum')==digest,'MP4 alterado. Movimento suspenso')
        if fresh.get('parents')==[target]: return
        check(fresh.get('parents')==[self.folder] and fresh.get('version')==version,
              'MP4 alterado ou movido. Movimento suspenso')
        query=urlencode(dict(addParents=target,removeParents=self.folder,fields='parents'))
        check(api(url+'?'+query,{},self.token,'PATCH')['parents']==[target],'Confira pasta de revisão')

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

class MediaDisconnected(RuntimeError):
    """O Android perdeu a conexão Binder durante uma operação de mídia."""
    uri=None

DOCUMENT_BASE='content://com.android.externalstorage.documents/document/primary%3ADownload%2F'

def auto_mp4(digest):
    """Nome estável por conteúdo. As conferências usam a soma completa."""
    check(isinstance(digest,str) and re.fullmatch('[a-f0-9]{32}',digest)
          and digest!=hashlib.md5(b'').hexdigest(),'AUTO | MP4 sem conteúdo ou sem soma válida no Drive.')
    return 'meme_'+digest[:16]+'.mp4'

def auto_preview():
    return (os.getenv('MODO')=='previa' and os.getenv('REUSAR_MP4','').strip()=='AUTO'
            and os.getenv('AUTORIZAR','NAO')=='NAO' and os.getenv('LIMPAR','NAO')=='NAO'
            and os.getenv('CAPA','NAO') in ('NAO','PRIMEIRA')
            and all(os.getenv(k)=='SIM' for k in ('VIA_DOWNLOADS','VIA_PLAYER','DOCUMENTOS_DIRETO')))

def is_video_document(uri):
    return isinstance(uri,str) and bool(re.fullmatch(
        re.escape(DOCUMENT_BASE)+r'meme_[a-f0-9]{16}\.mp4',uri))

def media_error(out):
    """Identifica falhas do comando content, inclusive quando ele termina com código zero."""
    if not out: return 'resposta vazia do Android'
    if re.search(r'\bDeadObjectException\b',out):
        return 'DeadObjectException'
    if re.search(r'SecurityException|permission deni|not allowed to access',out,re.I):
        permission=re.search(r'android\.permission\.([A-Z_]+)',out)
        return 'permissão negada'+(' ('+permission[1]+')' if permission else '')
    if re.search(r'could not find provider|unknown authority|failed to find provider',out,re.I):
        return 'provedor de mídia indisponível'
    if re.search(r'unknown uri|unknown volume|volume .+ not found',out,re.I):
        return 'volume ou coleção indisponível'
    if re.search(r'no such column|invalid column|syntax error',out,re.I):
        return 'coluna ou filtro incompatível'
    if re.search(r'\[ERROR\]|content: (?:inaccessible|not found)|unknown option',out,re.I):
        return 'comando content incompatível'
    exc=re.search(r'\b([A-Za-z]{1,55}Exception)\b',out)
    if exc: return exc[1]
    if re.search(r'error while|error:|exception\b',out,re.I):
        return 'erro do provedor de mídia'

class Phone:
    base='https://api.phonegrid.com'
    _media_user=' --user 0'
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
    @measured_session
    @contextmanager
    def session(self):
        attempts = 2 if os.getenv('MODO') == REEL_MODE else 1
        for attempt in range(1, attempts + 1):
            phase('Consulta inicial')
            info = self.call('info')
            check(str(info.get('envStatus')) == '2',
                  'Celular ocupado ou estado desconhecido. Esperado envStatus 2')
            started = time.monotonic()
            retry = False
            print(f'PhoneGrid | Inicialização {attempt}/{attempts}', flush=True)
            try:
                phase('Inicialização do Android')
                self.call('powerOn')
                for _ in range(20):
                    time.sleep(4)
                    try:
                        if self.shell('getprop sys.boot_completed') == '1':
                            break
                    except (RuntimeError, OSError):
                        pass
                else:
                    if attempt == attempts:
                        raise RuntimeError(f'Android indisponível após {attempts} tentativa(s)')
                    print('Android indisponível. Desligando antes de tentar novamente.', flush=True)
                    retry = True
                    continue
                # Uma vez entregue a sessão, nunca repetir a publicação.
                print('PhoneGrid | Android pronto', flush=True)
                phase('Preparação da mídia')
                yield
                return
            except BaseException:
                _clock.get().failed=_clock.get().phase
                raise
            finally:
                phase('Desligamento e confirmação')
                for i in range(3):
                    try:
                        self.call('powerOff')
                        print('Desligamento solicitado ao PhoneGrid.')
                        break
                    except Exception:
                        if i==2: raise RuntimeError('URGENTE confira o desligamento no PhoneGrid')
                        time.sleep(2)
                if retry or os.getenv("MODO") in ("galeria","previa","publicar",REEL_MODE):
                    confirmed = self.confirm_off()
                    if retry:
                        check(confirmed, 'Desligamento não confirmado. Nova tentativa cancelada.')
                        print('PhoneGrid | Nova tentativa em 10 segundos.', flush=True)
                        phase('Intervalo antes de religar')
                        time.sleep(10)
                print("Tempo entre pedido de início e verificação final (s)",round(time.monotonic()-started,1))
    def confirm_off(self):
        for _ in range(5):
            time.sleep(2)
            try:
                if str(self.call('info').get('envStatus'))=='2':
                    print('Desligamento confirmado. envStatus 2')
                    return True
            except Exception: pass
        print('ATENÇÃO desligamento não confirmado. Confira agora no PhoneGrid.')
        return False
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

    def auto_copy(self,digest,*,scheduled=False):
        """Somente uma confirmação explícita de ausência permite novo envio."""
        if scheduled:
            reel_authorization()
            check(env('REUSAR_MP4')==auto_mp4(digest),'Arquivo da agenda divergente')
            self.scheduled_name=auto_mp4(digest)
        else: check(auto_preview(),'AUTO exige prévia pelo app Arquivos, sem publicação nem limpeza.')
        name=auto_mp4(digest)
        self.path='/sdcard/Download/'+name
        out=self.shell('d=/sdcard/Download; f="$d/'+name+'"; '
                       'if [ ! -d "$d" ] || [ ! -r "$d" ] || [ ! -x "$d" ] || [ -L "$f" ]; '
                       'then echo MPUNAVAILABLE; elif [ ! -e "$f" ]; then echo MPMISSING; '
                       'elif [ -f "$f" ] && [ -r "$f" ]; then md5sum < "$f"; '
                       'else echo MPUNAVAILABLE; fi')
        if out=='MPMISSING':
            print('AUTO | Sem cópia com o nome da fila. Preparando o MP4 do Drive.',flush=True)
            return None
        match=re.fullmatch(r'([a-fA-F0-9]{32})(?:\s+-)?',out)
        check(match,'AUTO | Não foi possível conferir Downloads. Nenhum envio solicitado.')
        check(match[1].lower()==digest,
              'AUTO | Já existe um arquivo diferente com o nome calculado. Cópia preservada. Nenhum envio.')
        print('AUTO | Cópia da fila conferida. Sem novo envio.',flush=True)
        return self.gallery(name,digest,scan_first=True)

    def reuse(self,name,digest):
        check(re.fullmatch(r'meme_[a-f0-9]{16}\.mp4',name),'Nome de teste inválido')
        self.path='/sdcard/Download/'+name
        out=self.shell('md5sum '+self.path+' 2>/dev/null || true')
        check(out.startswith(digest+' '),'Cópia fixa ausente ou diferente do MP4 do Drive. Nenhum reenvio. '
              'Para acompanhar a fila em prévia via Downloads, use REUSAR_MP4=AUTO.')
        print('Cópia anterior conferida. Sem novo envio.')
        return self.gallery(name,digest,scan_first=True)

    def _media_command(self,operation,command):
        """Retorna só respostas válidas. Nunca registra a saída bruta do aparelho."""
        try:
            out=self.shell(command)
        except (RuntimeError,OSError) as exc:
            code=re.search(r'exeCommand código (\d+)',str(exc))
            reason='falha no exeCommand'+(' '+code[1] if code else '')
            if 'DeadObjectException' in str(exc): reason='DeadObjectException'
        else:
            reason=media_error(out)
            if not reason: return out
        self._media_errors.add(reason)
        print('MediaStore |',operation,'|',reason,flush=True)
        if reason=='DeadObjectException':
            raise MediaDisconnected(reason)
        return None

    def _media_query(self,collection,name):
        # O nome já foi validado. A seleção acontece no provedor, sem listar a galeria.
        label=collection.removeprefix('content://media/')
        out=self._media_command(label,
            f'content query --uri {collection}{self._media_user} '
            f'''--projection _id:_display_name --where "_display_name='{name}'" 2>&1''')
        if out is None: return None
        ids=set()
        for line in out.splitlines():
            if not re.search(r'_display_name\s*=\s*'+re.escape(name)+r'(?=,|\s*$)',line): continue
            match=re.search(r'\b_id\s*=\s*(\d+)\b',line)
            if match: ids.add(match[1])
        check(len(ids)<=1,'Mais de um registro para o mesmo nome. Confira a galeria.')
        if not ids:
            print('MediaStore |',label,'| sem correspondência exata')
        return next(iter(ids),None)

    def _verify_uri(self,uri,digest):
        # Os bytes ficam no Android. Somente a soma e possíveis erros voltam ao serviço.
        document=is_video_document(uri)
        try:
            out=self._media_command('leitura por Documentos' if document else 'leitura da URI',
                f'(content read --uri {uri}{self._media_user} | md5sum) 2>&1')
        except MediaDisconnected as exc:
            exc.uri=uri
            raise
        if out is None: return False
        match=re.fullmatch(r'([a-fA-F0-9]{32})(?:\s+-)?',out)
        if not match or match[1].lower()==hashlib.md5(b'').hexdigest():
            self._media_errors.add('leitura vazia ou inválida')
            print('MediaStore | a URI não devolveu conteúdo verificável')
            return False
        check(match[1].lower()==digest,'O conteúdo da URI difere do arquivo esperado. Confira a galeria.')
        if document:
            print('Documentos | MP4 confirmado por conteúdo.')
        else:
            print('Registro de mídia confirmado por conteúdo.')
        return True

    def gallery(self,name,digest,scan_first=False):
        check(re.fullmatch(r'meme_[a-f0-9]{16}\.(mp4|png)',name),'Nome inválido')
        check(re.fullmatch('[a-f0-9]{32}',digest),'MD5 inválido')
        kind='images' if name.endswith('.png') else 'video'
        self._media_errors=set()
        try:
            real=self.shell('readlink -f /sdcard/Download/'+name+' 2>/dev/null || true')
        except (RuntimeError,OSError):
            real=''
        match=re.fullmatch(r'/storage/emulated/(\d+)/Download/'+re.escape(name),real)
        user=match[1] if match else '0'
        self._media_user=' --user '+user
        path='/storage/emulated/'+user+'/Download/'+name
        # A capa de Recentes já está no aparelho e não requer transferência.
        no_cover_upload=(os.getenv('CAPA','NAO')=='NAO' or
                   (os.getenv('CAPA')=='PRIMEIRA' and os.getenv('MODO') in PLAYER_MODES))
        automatic=auto_preview() or getattr(self,'scheduled_name',None)==name
        if (scan_first or automatic) and os.getenv('DOCUMENTOS_DIRETO')=='SIM':
            expected=auto_mp4(digest) if automatic else os.getenv('REUSAR_MP4','').strip()
            check(kind=='video' and os.getenv('MODO') in PLAYER_MODES and expected==name
                  and no_cover_upload and os.getenv('LIMPAR','NAO')=='NAO',
                  'Documentos direto exige o MP4 verificado, sem capa do Drive e sem limpeza')
            print('Documentos | conferindo diretamente a cópia em Download.')
            uri=DOCUMENT_BASE+name
            try:
                if self._verify_uri(uri,digest): return uri
            except MediaDisconnected:
                pass
            raise RuntimeError('Falha ao ler o vídeo por Documentos. '+', '.join(sorted(self._media_errors)))
        bases=[f'content://media/{vol}/{kind}/media' for vol in ('external','external_primary')]

        def lookup(base):
            row=self._media_query(base,name)
            if row:
                uri=base+'/'+row
                if self._verify_uri(uri,digest): return uri

        def scan_file():
            print('Solicitando indexação individual pelo MediaStore.')
            scan=self._media_command('scan_file',
                f'content call --uri content://media{self._media_user} --method scan_file --arg {path} 2>&1')
            if not scan: return None
            # Só reaproveite o volume e o ID numérico. Ignore parâmetros da resposta.
            hits=set(re.findall(r'content://media/(external(?:_primary)?)/('+
                kind+r'/media|file|downloads)/(\d+)(?=[?\s}\],]|$)',scan))
            check(len(hits)<=1,'A indexação retornou vários endereços. Confira a galeria.')
            if not hits:
                if re.search(r'(?:STREAM|Result:)\s*=?\s*null\b',scan,re.I):
                    detail='resultado nulo'
                elif 'ParcelledData' in scan:
                    detail='resposta não decodificada pelo Android'
                elif 'content://' in scan:
                    detail='endereço de mídia incompatível'
                else:
                    detail='sem URI reconhecível'
                print('MediaStore | scan_file |',detail)
                return None
            volume,collection,row=hits.pop()
            print('MediaStore | scan_file retornou',volume+'/'+collection)
            # Um ID de Files/Downloads é só uma pista. Teste sempre a URI tipada.
            uri=f'content://media/{volume}/{kind}/media/{row}'
            if self._verify_uri(uri,digest): return uri

        # Para reuso, peça a URI antes da consulta que falhou na sessão anterior.
        scanned=False
        try:
            if not scan_first:
                uri=lookup(bases[0])
                if uri: return uri
            scanned=True
            uri=scan_file()
            if uri: return uri
            if scan_first:
                uri=lookup(bases[0])
                if uri: return uri
            print('Solicitando indexação pelo caminho completo.')
            self._media_command('indexação por broadcast',
                'am broadcast -a android.intent.action.MEDIA_SCANNER_SCAN_FILE -d file://'+path+' 2>&1')
            for delay in (2,4):
                time.sleep(delay)
                for base in bases:
                    uri=lookup(base)
                    if uri: return uri
                if any('permissão' in reason for reason in self._media_errors): break
            for key in ('file','downloads'):
                row=self._media_query('content://media/external/'+key,name)
                if row:
                    uri=bases[0]+'/'+row
                    if self._verify_uri(uri,digest): return uri
        except MediaDisconnected as lost:
            # Todas as coleções acima usam o mesmo provedor. Uma única recuperação
            # com um novo cliente, sem religar o aparelho nem repetir o upload.
            print('MediaStore | conexão perdida. Nova tentativa em 3 segundos.',flush=True)
            time.sleep(3)
            try:
                if lost.uri:
                    if self._verify_uri(lost.uri,digest): return lost.uri
                else:
                    if not scanned:
                        uri=scan_file()
                        if uri: return uri
                    uri=lookup(bases[1])
                    if uri: return uri
            except MediaDisconnected:
                print('MediaStore | conexão caiu novamente. Encerrando consultas à galeria.')

            # Documentos pode abrir o arquivo sem depender do índice da galeria.
            # Restrito aos testes do MP4 sem capa do Drive. Não serve para limpeza ou publicação.
            if (kind=='video' and os.getenv('MODO') in ('galeria','previa')
                    and no_cover_upload and os.getenv('LIMPAR','NAO')=='NAO'):
                print('Documentos | testando leitura do MP4 em Download.')
                uri=DOCUMENT_BASE+name
                try:
                    if self._verify_uri(uri,digest): return uri
                except MediaDisconnected:
                    print('Documentos | conexão indisponível.')
            raise RuntimeError('Arquivo íntegro, sem URI verificada. '+
                               ', '.join(sorted(self._media_errors))+
                               '. Confira o serviço de mídia com o suporte do PhoneGrid.') from None
        if self._media_errors:
            raise RuntimeError('Arquivo íntegro, mas sem URI de mídia verificada. '+', '.join(sorted(self._media_errors)))
        raise RuntimeError('Arquivo íntegro, sem registro na coleção '+kind+'. Confira a indexação e o formato da mídia.')

    def clean(self,uri,digest,name=None):
        if name:
            check(re.fullmatch(r'meme_[a-f0-9]{16}\.png',name),'Capa inválida')
            self.path='/sdcard/Download/'+name
        kind='images' if name else 'video'

        check(self.shell('md5sum '+self.path).startswith(digest+' '),'Vídeo local mudou')
        check(re.fullmatch('content://media/external(?:_primary)?/'+kind+'/media/[0-9]+',uri),'URI inválida')
        expected=self.path.split('/')[-1]
        row=self.shell('content query --uri '+uri+self._media_user+' --projection _display_name 2>&1')
        check(not media_error(row) and re.search(r'_display_name\s*=\s*'+re.escape(expected)+r'\s*$',row),'Galeria mudou')
        self.shell('content delete --uri '+uri+self._media_user)
        check(self.shell('test ! -e '+self.path+' && echo ok')=='ok','Confira a limpeza local')
