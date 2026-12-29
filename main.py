import hashlib
import visao
from ajustes import assets,slot
import os, time, re, sqlite3, secrets, datetime, sys, fcntl
from zoneinfo import ZoneInfo
from urllib.error import HTTPError
from services import Drive,Phone,env,check,is_video_document
from instagram import Instagram,FIRST_RECENT,TYPEABLE_CAPTION

def reserve(db,mode):
    if mode not in ('galeria','previa','teste_visao'): return True
    key=env('TESTE_ID')
    check(re.fullmatch('[a-zA-Z0-9_-]{1,50}',key),'Confira TESTE_ID')
    db.execute('CREATE TABLE IF NOT EXISTS testes(id TEXT PRIMARY KEY,modo TEXT,criado TEXT DEFAULT CURRENT_TIMESTAMP)')
    if not db.execute('INSERT OR IGNORE INTO testes(id,modo) VALUES (?,?)',(key,mode)).rowcount:
        print('Teste já utilizado. Nenhum novo acionamento.')
        return False
    print('Teste reservado para uma única tentativa.')
    return True

def run(db,drive,phone,mode,day):
    check(mode!='teste_visao','O teste de visão deve rodar isolado do PhoneGrid.')
    visao.validate(mode)
    if os.getenv('VIA_DOWNLOADS')=='SIM':
        check(mode=='previa' and os.getenv('LIMPAR','NAO')=='NAO'
              and os.getenv('VIA_PLAYER')=='SIM' and os.getenv('DOCUMENTOS_DIRETO')=='SIM'
              and re.fullmatch(r'meme_[a-f0-9]{16}\.mp4',os.getenv('REUSAR_MP4','').strip())
              and os.getenv('CAPA','NAO') in ('NAO',FIRST_RECENT),
              'VIA_DOWNLOADS exige previa com VIA_PLAYER=SIM, DOCUMENTOS_DIRETO=SIM, '
              'REUSAR_MP4 válido, CAPA=PRIMEIRA ou NAO e LIMPAR=NAO')
    if os.getenv('VIA_PLAYER')=='SIM' or os.getenv('IA_TELA')=='SIM':
        check(mode=='previa' and os.getenv('LIMPAR','NAO')=='NAO',
              'VIA_PLAYER e IA_TELA exigem MODO=previa e LIMPAR=NAO')
        if os.getenv('IA_TELA')=='SIM': env('OPENAI_API_KEY')
    first_recent=os.getenv('CAPA')==FIRST_RECENT
    if first_recent:
        check(mode=='previa' and os.getenv('LIMPAR','NAO')=='NAO',
              'CAPA=PRIMEIRA só funciona em MODO=previa com LIMPAR=NAO')
    db.execute('CREATE TABLE IF NOT EXISTS fila(dia TEXT PRIMARY KEY,arquivo TEXT UNIQUE,md5 TEXT UNIQUE,ref TEXT,estado TEXT)')
    if db.execute("SELECT 1 FROM fila WHERE dia=? OR estado IN ('preparando','incerto')",(day,)).fetchone():
        print('Pausa. Horário já usado ou publicação para revisar.'); return
    f=next((f for f in drive.videos() if not db.execute('SELECT 1 FROM fila WHERE arquivo=? OR md5=?',(f['id'],f['md5Checksum'])).fetchone()),None)
    if not f: print('Sem MP4 novo na fila.'); return
    print('Primeiro vídeo disponível',f['name'][:90])
    ref=secrets.token_hex(8)
    marker='M'+ref[:10]
    caption,cover=assets(drive,f,marker)
    if os.getenv('VIA_PLAYER')=='SIM':
        check(TYPEABLE_CAPTION.fullmatch(caption),
              'Use uma legenda e hashtags simples pelo player, sem emojis ou acentos. Confira a descrição no Drive.')
    print('Legenda validada para envio, caracteres',len(caption),'| capa',os.getenv('CAPA','NAO'))
    if caption==marker:
        print('Legenda contém apenas a referência. A descrição do MP4 está vazia.')
    if mode=='diagnostico':
        print('Estado do PhoneGrid',phone.call('info').get('envStatus'),'| nenhum comando enviado ao Android'); return
    name='meme_'+ref+'.mp4'
    user=env('PERFIL').lower().lstrip('@')
    check(re.fullmatch('[a-z0-9._]{1,30}',user),'Confira o @')
    if mode=='publicar':
        check(env('AUTORIZAR')=='PUBLICAR @'+user,'Confirme o perfil em AUTORIZAR')
    reuse=os.getenv('REUSAR_MP4','').strip() if mode in ('galeria','previa') else ''
    if os.getenv('DOCUMENTOS_DIRETO')=='SIM':
        check(mode=='previa' and reuse and not cover and os.getenv('LIMPAR','NAO')=='NAO',
              'DOCUMENTOS_DIRETO exige previa com REUSAR_MP4, sem capa do Drive e sem limpeza')
    if reuse:
        check(re.fullmatch(r'meme_[a-f0-9]{16}\.mp4',reuse),'Confira REUSAR_MP4')
        name=reuse
    else:
        video=drive.download(f)
    print('Arquivo Android',name,'| referência',marker,flush=True)
    def state(status):
        db.execute('UPDATE fila SET estado=? WHERE dia=?',(status,day))
        print(status,flush=True)
    if mode=='publicar':
        db.execute("INSERT INTO fila VALUES (?,?,?,?,'preparando')",(day,f['id'],f['md5Checksum'],marker))
    if visao.enabled():
        print('Visão | habilitada apenas para prévia | limite',os.getenv('VISAO_MAX','3'),flush=True)
    print('V3.0 | Iniciando sessão do PhoneGrid.')
    with phone.session():
        if reuse:
            uri=phone.reuse(name,f['md5Checksum'])
        else:
            phone.stage(video,name)
            uri=phone.transfer(video,name,f['md5Checksum'])
        document=is_video_document(uri)
        if document:
            check(mode in ('galeria','previa') and not cover and os.getenv('LIMPAR','NAO')=='NAO',
                  'Documentos disponível apenas em testes sem capa do Drive e sem limpeza.')
        cover_name=FIRST_RECENT if first_recent else None
        if cover:
            cover_name=name.replace('.mp4','.png')
            digest=hashlib.md5(cover).hexdigest()
            phone.stage(cover,cover_name)
            cover_uri=phone.transfer(cover,cover_name,digest)
        if document:
            print('Acesso por Documentos confirmado. Galeria sem confirmação.')
        else:
            print('Galeria confirmada')
        if mode=='galeria': return
        app=Instagram(phone,user)
        app.prepare(uri,caption,cover_name)
        if mode=='previa':
            print('Prévia validada. Não foi tocado Compartilhar.'); return
        button=app.button(caption)
        state('incerto')
        app.tap(button)
        app.confirm(marker)
        state('confirmado')
        if os.getenv('LIMPAR')=='SIM':
            phone.clean(uri,f['md5Checksum'])
            if cover: phone.clean(cover_uri,digest,cover_name)
            state('local_limpo')
            drive.archive(f)
            state('concluido')

def main():
    mode=os.getenv('MODO','pausa')
    if mode=='pausa': print('Pausado'); return
    if mode=='telefone':
        info=Phone().call('info')
        print('PhoneGrid conectado. envStatus',info.get('envStatus'),'| nenhum comando enviado ao aparelho')
        return
    if mode=='revisar':
        import fila
        return
    check(mode in ('diagnostico','galeria','previa','publicar','teste_visao'),'MODO inválido')
    now=datetime.datetime.now(ZoneInfo('America/Sao_Paulo'))
    day=slot(now)
    check(os.getenv('CAPA','NAO') in ('SIM','NAO',FIRST_RECENT),'Confira CAPA')
    for flag in ('LIMPAR','DOCUMENTOS_DIRETO','VIA_PLAYER','VIA_DOWNLOADS','IA_TELA','IA_VISAO'):
        check(os.getenv(flag,'NAO') in ('SIM','NAO'),'Confira '+flag)
    if mode=='teste_visao':
        check(visao.enabled(),'Ative IA_VISAO=SIM para o teste da API.')
    visao.validate(mode)
    if mode in ('galeria','previa','publicar','teste_visao'):
        check(os.path.ismount('/data') and os.path.isdir('/data'),'Monte o volume persistente em /data antes do teste')
    if mode=='publicar':
        if not day: print('Fora do horário'); return
        if os.getenv('LIMPAR')=='SIM':
            target=env('PUBLICADOS_ID')
            check(target!=env('PASTA_ID') and re.fullmatch('[a-zA-Z0-9_-]+',target),'Confira PUBLICADOS_ID')
        check(os.path.ismount('/data') or os.getenv('RAILWAY_VOLUME_MOUNT_PATH')=='/data','Monte o volume em /data')
    path='/data' if os.path.isdir('/data') else '.'
    with open(path+'/fila.lock','a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        db=sqlite3.connect(path+'/fila.db',isolation_level=None)
        try:
            if not reserve(db,mode): return
            if mode=='teste_visao':
                visao.calibrate()
                return
            run(db,Drive(),Phone(),mode,day or now.date().isoformat())
        finally: db.close()

def stop():
    # Uma falha de teste já ficou registrada. Evita retentativa por código de saída.
    sys.exit(0 if os.getenv('MODO') in ('galeria','previa','teste_visao') else 1)

if __name__=='__main__':
    try: main()
    except HTTPError as e:
        print('Falha HTTP',e.code,'em',e.url.split('/')[2]); stop()
    except Exception as e:
        if os.getenv('MODO')=='teste_visao':
            print('Teste interrompido.',str(e) if type(e)==RuntimeError else type(e).__name__,'PhoneGrid não acionado.')
            stop()
        print('Interrompido.',str(e) if type(e)==RuntimeError else type(e).__name__,'Confira a fila e o desligamento.'); stop()
