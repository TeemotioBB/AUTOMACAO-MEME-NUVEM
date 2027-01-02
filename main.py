from services import phase
import hashlib
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
import colar
import visao
from ajustes import assets,slot
import os, time, re, sqlite3, secrets, datetime, sys, fcntl
from zoneinfo import ZoneInfo
from urllib.error import HTTPError
from services import (Drive,Phone,env,check,is_video_document,REEL_MODE,PLAYER_MODES,reel_authorization,
                      auto_mp4,auto_preview,DOCUMENT_BASE)
from instagram import Instagram,FIRST_RECENT,TYPEABLE_CAPTION,cover_first

def reserve(db,mode):
    if mode not in ('galeria','previa','teste_visao',REEL_MODE): return True
    key=env('TESTE_ID')
    check(re.fullmatch('[a-zA-Z0-9_-]{1,50}',key),'Confira TESTE_ID')
    db.execute('CREATE TABLE IF NOT EXISTS testes(id TEXT PRIMARY KEY,modo TEXT,criado TEXT DEFAULT CURRENT_TIMESTAMP)')
    if not db.execute('INSERT OR IGNORE INTO testes(id,modo) VALUES (?,?)',(key,mode)).rowcount:
        print('Teste já utilizado. Nenhum novo acionamento.')
        return False
    print('Publicação reservada para uma única tentativa.' if mode==REEL_MODE else
          'Teste reservado para uma única tentativa.')
    return True

def run(db,drive,phone,mode,day,*,selected=None):
    check(mode!='teste_visao','O teste de visão deve rodar isolado do PhoneGrid.')
    configured=os.getenv('REUSAR_MP4','').strip()
    automatic=configured=='AUTO'
    if automatic:
        check(mode=='previa' and auto_preview(),
              'REUSAR_MP4=AUTO exige MODO=previa, AUTORIZAR=NAO, LIMPAR=NAO, VIA_DOWNLOADS=SIM, '
              'VIA_PLAYER=SIM, DOCUMENTOS_DIRETO=SIM e CAPA=PRIMEIRA ou NAO.')
    if mode==REEL_MODE: reel_authorization()
    visao.validate(mode)
    paste_mode=colar.configured(mode,cover_first())
    if os.getenv('VIA_DOWNLOADS')=='SIM':
        check(mode in PLAYER_MODES and os.getenv('LIMPAR','NAO')=='NAO'
              and os.getenv('VIA_PLAYER')=='SIM' and os.getenv('DOCUMENTOS_DIRETO')=='SIM'
              and (automatic or re.fullmatch(r'meme_[a-f0-9]{16}\.mp4',configured))
              and os.getenv('CAPA','NAO') in ('NAO',FIRST_RECENT),
              'VIA_DOWNLOADS exige previa ou publicar_reel com VIA_PLAYER=SIM, DOCUMENTOS_DIRETO=SIM, '
              'REUSAR_MP4 válido, CAPA=PRIMEIRA ou NAO e LIMPAR=NAO')
    if os.getenv('VIA_PLAYER')=='SIM' or os.getenv('IA_TELA')=='SIM':
        check(mode in PLAYER_MODES and os.getenv('LIMPAR','NAO')=='NAO',
              'VIA_PLAYER e IA_TELA exigem MODO=previa e LIMPAR=NAO fora de publicar_reel')
        if os.getenv('IA_TELA')=='SIM': env('OPENAI_API_KEY')
    first_recent=os.getenv('CAPA')==FIRST_RECENT
    if first_recent:
        check(mode in PLAYER_MODES and os.getenv('LIMPAR','NAO')=='NAO',
              'CAPA=PRIMEIRA exige previa ou publicar_reel com LIMPAR=NAO')
    db.execute('CREATE TABLE IF NOT EXISTS fila(dia TEXT PRIMARY KEY,arquivo TEXT UNIQUE,md5 TEXT UNIQUE,ref TEXT,estado TEXT)')
    db.execute("CREATE TABLE IF NOT EXISTS revisao(dia TEXT PRIMARY KEY,origem TEXT,destino TEXT,versao TEXT)")
    if db.execute("SELECT 1 FROM fila WHERE dia=? OR estado='preparando' OR (estado='incerto' AND NOT EXISTS (SELECT 1 FROM revisao WHERE revisao.dia=fila.dia))",(day,)).fetchone():
        print('Pausa. Horário já usado ou publicação para revisar.'); return
    f=selected or next((f for f in drive.videos() if not db.execute('SELECT 1 FROM fila WHERE arquivo=? OR md5=?',(f['id'],f['md5Checksum'])).fetchone()),None)
    if not f: print('Sem MP4 novo na fila.'); return
    print('Primeiro vídeo disponível',f['name'][:90])
    ref=secrets.token_hex(8)
    marker='M'+ref[:10]
    # Legenda opcional para este vídeo. Não altera a descrição no Drive nem o agendamento antigo.
    custom=os.getenv('LEGENDA_REEL','').strip() if mode in PLAYER_MODES and os.getenv('VIA_DOWNLOADS')=='SIM' else ''
    if paste_mode!='NAO':
        caption,cover=colar.text(custom,marker,paste_mode),None
        jar=colar.verify_jar()
        print('Colagem | modo',paste_mode,'| linhas',caption.count('\n')+1,flush=True)
    else:
        jar=None
        caption,cover=assets(drive,dict(f,description=custom) if custom else f,marker)
    if mode==REEL_MODE or cover_first():
        check(caption!=marker,'Preencha a descrição do MP4 no Drive ou LEGENDA_REEL antes de iniciar.')
    if os.getenv('VIA_PLAYER')=='SIM' and jar is None:
        tags=' '.join(os.getenv('HASHTAGS','').split())
        check(not tags or TYPEABLE_CAPTION.fullmatch(tags),
              'HASHTAGS contém caracteres incompatíveis com o teclado simples. Deixe HASHTAGS vazio.')
        source='LEGENDA_REEL' if custom else 'descrição do Drive ou banco de legendas'
        check(TYPEABLE_CAPTION.fullmatch(caption),
              f'Confira {source}. No teclado simples use texto sem emojis ou acentos. Símbolos aceitos ._#!?,-. '
              'Para japonês e emojis use LEGENDA_REEL, COLAR_LEGENDA=EXATA e ENTRADA_LEGENDA=CAMPO na prévia com capa PRIMEIRA.')
    print('Legenda validada para envio, caracteres',len(caption),'| capa',os.getenv('CAPA','NAO'))
    if cover_first():
        print('Ordem | capa, legenda e conferência final | legenda de',
              'LEGENDA_REEL' if custom else 'Drive ou banco de legendas',flush=True)
    if caption==marker:
        print('Legenda contém apenas a referência. A descrição do MP4 está vazia.')
    if mode=='diagnostico':
        print('Estado do PhoneGrid',phone.call('info').get('envStatus'),'| nenhum comando enviado ao Android'); return
    name='meme_'+ref+'.mp4'
    user=env('PERFIL').lower().lstrip('@')
    check(re.fullmatch('[a-z0-9._]{1,30}',user),'Confira o @')
    if mode in ('publicar',REEL_MODE):
        check(env('AUTORIZAR')=='PUBLICAR @'+user,'Confirme o perfil em AUTORIZAR')
    reuse=configured if mode in ('galeria','previa',REEL_MODE) else ''
    if os.getenv('DOCUMENTOS_DIRETO')=='SIM':
        check(mode in PLAYER_MODES and reuse and not cover and os.getenv('LIMPAR','NAO')=='NAO',
              'DOCUMENTOS_DIRETO exige previa ou publicar_reel com REUSAR_MP4, sem capa do Drive e sem limpeza')
    if automatic:
        name=auto_mp4(f.get('md5Checksum'))
        size=str(f.get('size',''))
        check(re.fullmatch('[0-9]{1,12}',size) and 0<int(size)<=100*1024**2,
              'AUTO | Confira o tamanho do MP4 no Drive. Limite de 100 MiB.')
    elif reuse:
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
        print('Visão | auxílio à navegação | limite',os.getenv('VISAO_MAX','3'),flush=True)
    print('V4.1 | Iniciando sessão do PhoneGrid. Modo',mode,flush=True)
    if mode=='previa': print('Prévia | Compartilhar bloqueado durante todo o teste.',flush=True)
    started=time.monotonic()
    fast=os.getenv('OTIMIZAR')=='SIM' and (automatic or selected is not None)
    # O executor fica fora da sessão para uma falha na colagem não atrasar o desligamento.
    with ExitStack() as workers, phone.session(), ExitStack() as inputs:
        phase('Preparação da mídia')
        def probe():
            phase('Conferência de cópia no celular')
            if automatic:
                return phone.auto_copy(f['md5Checksum'])
            check(mode==REEL_MODE and name==auto_mp4(f['md5Checksum']),'MP4 da agenda divergente')
            return phone.auto_copy(f['md5Checksum'],scheduled=True)

        download=None
        if fast:
            uri=probe()
            if uri is None and jar is not None:
                # Só o GET do Drive roda em paralelo. O Android permanece sequencial.
                pool=workers.enter_context(ThreadPoolExecutor(max_workers=1))
                download=pool.submit(drive.download,f)
        phase('Preparação da entrada de texto')
        paste=inputs.enter_context(colar.session(phone.shell if jar else None,jar,caption))
        if automatic or selected is not None:
            if not fast:
                uri=probe()
            if uri is None:
                phase('Download do Drive ou espera restante')
                video=download.result() if download is not None else drive.download(f)
                phase('Envio temporário do MP4')
                phone.stage(video,name)
                phase('Transferência e verificação do MP4')
                uri=phone.transfer(video,name,f['md5Checksum'])
            check(uri==DOCUMENT_BASE+name,'AUTO | Documento diferente do MP4 da fila. Instagram não acionado.')
            print('AUTO | MP4 verificado em Downloads.',name,flush=True)
        elif reuse:
            phase('Conferência de cópia no celular')
            uri=phone.reuse(name,f['md5Checksum'])
        else:
            phase('Envio temporário do MP4')
            phone.stage(video,name)
            phase('Transferência e verificação do MP4')
            uri=phone.transfer(video,name,f['md5Checksum'])
        document=is_video_document(uri)
        if mode==REEL_MODE:
            check(document,'MP4 por Documentos não confirmado. Publicação bloqueada.')
        if document:
            check(mode in ('galeria','previa',REEL_MODE) and not cover and os.getenv('LIMPAR','NAO')=='NAO',
                  'Documentos disponível apenas em testes ou no modo publicar_reel autorizado, sem capa do Drive e sem limpeza.')
        cover_name=FIRST_RECENT if first_recent else None
        if cover:
            cover_name=name.replace('.mp4','.png')
            digest=hashlib.md5(cover).hexdigest()
            phase('Transferência da capa')
            phone.stage(cover,cover_name)
            cover_uri=phone.transfer(cover,cover_name,digest)
        if document:
            print('Acesso por Documentos confirmado. Galeria sem confirmação.')
        else:
            print('Galeria confirmada')
        if mode=='galeria': return
        phase('Abertura do Instagram e perfil')
        app=Instagram(phone,user,auto_name=name) if automatic else Instagram(phone,user)
        if paste is not None: app.paste_caption=paste
        print('Tempo até abrir Instagram | %.1f s' % (time.monotonic()-started),flush=True)
        app.prepare(uri,caption,cover_name)
        print('Tempo até preparar o Reel | %.1f s' % (time.monotonic()-started),flush=True)
        if mode=='previa':
            if app.preview_warning is True:
                print('Prévia | capa e legenda conferidas. Publicação bloqueada. Não foi tocado Compartilhar.')
                return
            print('Prévia validada. Não foi tocado Compartilhar.'); return
        if mode==REEL_MODE:
            # Persista o bloqueio antes do único toque. Um timeout não autoriza reenvio.
            def before_share():
                if selected is not None:
                    db.execute('BEGIN IMMEDIATE')
                    db.execute('INSERT INTO revisao VALUES (?,?,?,?)',(day,drive.folder,env('CONFERIR_ID'),f['version']))
                db.execute("INSERT INTO fila VALUES (?,?,?,?,'incerto')",(day,f['id'],f['md5Checksum'],marker))
                db.commit()
                print('Publicação | referência',marker,'| conferir manualmente.' if selected else '| incerto até confirmar no perfil.',flush=True)
            phase('Validação final do envio')
            app.share_reel(caption,before_share)
            if selected is not None:
                state('toque_recebido')
                print('Tempo até Compartilhar desde início da sessão | %.1f s' % (time.monotonic()-started),flush=True)
                print('Toque executado. Publicação não verificada.',flush=True)
                phase('Espera após compartilhar')
                time.sleep(30)
                return
        else:
            check(mode=='publicar','Modo sem autorização de publicação.')
            button=app.button(caption)
            state('incerto')
            app.tap(button)
        if paste_mode=='EXATA':
            # Uma legenda reutilizada não distingue o Reel novo de um antigo.
            phase('Espera após compartilhar')
            time.sleep(30)
            print('Publicação | sem código público, estado incerto. Confira o perfil e revise a fila.'
                  ' Não repita o envio.',flush=True)
            return
        phase('Verificação no perfil')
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
    check(mode in ('diagnostico','galeria','previa','publicar','teste_visao',REEL_MODE),'MODO inválido')
    now=datetime.datetime.now(ZoneInfo('America/Sao_Paulo'))
    day=slot(now)
    check(os.getenv('CAPA','NAO') in ('SIM','NAO',FIRST_RECENT),'Confira CAPA')
    for flag in ('LIMPAR','DOCUMENTOS_DIRETO','VIA_PLAYER','VIA_DOWNLOADS','IA_TELA','IA_VISAO'):
        check(os.getenv(flag,'NAO') in ('SIM','NAO'),'Confira '+flag)
    if mode=='teste_visao':
        check(visao.enabled(),'Ative IA_VISAO=SIM para o teste da API.')
    if mode==REEL_MODE: reel_authorization()
    visao.validate(mode)
    if mode in ('galeria','previa','publicar','teste_visao',REEL_MODE):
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
