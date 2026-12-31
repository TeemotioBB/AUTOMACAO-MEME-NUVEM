"""Uma execução curta por cron. Uma fila persistente por celular."""
import datetime as dt
import fcntl
import json
from urllib.error import HTTPError
from urllib.parse import urlsplit
import os
import re
import secrets
import sqlite3
from contextlib import contextmanager, closing
from zoneinfo import ZoneInfo

from ajustes import slot
from services import Drive, Phone, env, check, auto_mp4, REEL_MODE
from main import run

TZ=ZoneInfo('America/Sao_Paulo')

@contextmanager
def settings(config):
    old=os.environ.copy()
    try:
        os.environ.update(config)
        yield
    finally:
        os.environ.clear()
        os.environ.update(old)

def http_detail(exc):
    host=urlsplit(exc.url or '').hostname
    origin={'oauth2.googleapis.com':'Google OAuth','www.googleapis.com':'Google Drive',
            'api.phonegrid.com':'PhoneGrid'}.get(host,'serviço externo')
    detail=''
    if host=='oauth2.googleapis.com':
        try:
            code=json.loads(exc.read(8192)).get('error')
            detail={'invalid_client':'invalid_client | Confira GOOGLE_ID e GOOGLE_SECRET do mesmo cliente.',
                    'invalid_grant':'invalid_grant | Autorize novamente o Drive e confira GOOGLE_REFRESH.',
                    'deleted_client':'deleted_client | Cliente removido. Gere novas credenciais.',
                    'unauthorized_client':'unauthorized_client | Confira o cliente OAuth de computador.'}.get(code,'')
        except Exception:
            pass
    return f'{origin} HTTP {exc.code} {detail}'.strip()

def connect_drive():
    print('Autenticando no Google...',flush=True)
    for key in ('GOOGLE_ID','GOOGLE_SECRET','GOOGLE_REFRESH'):
        value=os.getenv(key,'').strip()
        check(not value.startswith(('INSIRA_','SEU_','COLOQUE_')),key+' contém texto de exemplo.')
    result=Drive()
    print('Google OK.',flush=True)
    return result

def pages():
    result=[]
    used=set()
    for suffix in ('','_2'):
        mode=os.getenv('AGENDA'+suffix,'PAUSA').strip()
        check(mode in ('PAUSA','SIMULAR','PREVIA','PREVIA_AGORA','ATIVA'),'Confira AGENDA'+suffix)
        if mode=='PAUSA': continue
        manual=mode=='PREVIA_AGORA'
        cfg={k:env(k+suffix) for k in ('PERFIL','PHONE_ID','PASTA_ID','LEGENDA_REEL')}
        if manual:
            check(os.getenv('AUTORIZAR'+suffix,'NAO').strip()=='NAO','Use AUTORIZAR=NAO para a prévia manual')
            seq=os.getenv('PREVIA_ID'+suffix,'1').strip()
            check(re.fullmatch('[A-Za-z0-9_-]{1,40}',seq),'Confira PREVIA_ID')
            cfg.update(PREVIA_ID=seq,HORARIOS='00:00',CONFERIR_ID='')
        else:
            cfg.update(HORARIOS=env('HORARIOS'+suffix),CONFERIR_ID=env('CONFERIR_ID'+suffix))
        cfg['PERFIL']=cfg['PERFIL'].lower().removeprefix('@')
        check(re.fullmatch('[a-z0-9._]{1,30}',cfg['PERFIL']) and re.fullmatch('[1-9][0-9]*',cfg['PHONE_ID']),
              'Confira perfil e celular')
        for key in ('PERFIL','PHONE_ID','PASTA_ID','CONFERIR_ID'):
            if manual and key=='CONFERIR_ID': continue
            value=cfg[key]
            kind='pasta' if key in ('PASTA_ID','CONFERIR_ID') else key
            if kind=='pasta': check(re.fullmatch('[a-zA-Z0-9_-]+',value),'Use o ID da pasta')
            check((kind,value) not in used,'Cada página precisa de perfil, celular e pastas exclusivos')
            used.add((kind,value))
        live=mode=='ATIVA'
        auth=env('AUTORIZAR'+suffix) if live else 'NAO'
        check(not live or auth=='PUBLICAR @'+cfg['PERFIL'],'Confira AUTORIZAR'+suffix)
        cfg['LIBERAR_REF']=os.getenv('LIBERAR_REF'+suffix,'').strip()
        cfg['OTIMIZAR']=os.getenv('OTIMIZAR'+suffix,os.getenv('OTIMIZAR','SIM')).strip()
        check(cfg['OTIMIZAR'] in ('SIM','NAO'),'Use OTIMIZAR=SIM ou NAO')
        cfg.update(MODO=REEL_MODE if live else 'previa',AUTORIZAR=auth,REUSAR_MP4='AUTO',
                   VIA_DOWNLOADS='SIM',VIA_PLAYER='SIM',DOCUMENTOS_DIRETO='SIM',
                   LIMPAR='NAO',IA_TELA='NAO',CAPA='PRIMEIRA',ORDEM_REEL='CAPA_PRIMEIRO',
                   COLAR_LEGENDA='EXATA',ENTRADA_LEGENDA='CAMPO',HASHTAGS='')
        with settings(cfg): slot(dt.datetime.now(TZ))
        result.append((mode,cfg,'/data/fila'+suffix+'.db'))
    modes={m for m,_,_ in result}
    check(not ('PREVIA_AGORA' in modes and 'ATIVA' in modes),'Pause a outra página antes da prévia manual')
    return result

def setup(db):
    db.execute('CREATE TABLE IF NOT EXISTS fila(dia TEXT PRIMARY KEY,arquivo TEXT UNIQUE,md5 TEXT UNIQUE,ref TEXT,estado TEXT)')
    db.execute('CREATE TABLE IF NOT EXISTS revisao(dia TEXT PRIMARY KEY,origem TEXT,destino TEXT,versao TEXT)')
    db.execute('CREATE TABLE IF NOT EXISTS agenda(dia TEXT PRIMARY KEY)')
    db.execute('CREATE TABLE IF NOT EXISTS identidade(perfil TEXT, celular TEXT, pasta TEXT)')
    identity=(env('PERFIL'),env('PHONE_ID'),env('PASTA_ID'))
    old=db.execute('SELECT * FROM identidade').fetchone()
    if old: check(old==identity,'Identidade da fila mudou. Confira a configuração.')

def choose(db,drive):
    chosen=None
    count=0
    for f in drive.videos():
        if not (f.get('version') and re.fullmatch('[a-f0-9]{32}',f.get('md5Checksum',''))
                and 0<int(f.get('size',0))<=100*1024**2): continue
        if db.execute('SELECT 1 FROM fila WHERE arquivo=? OR md5=?',(f['id'],f['md5Checksum'])).fetchone(): continue
        count+=1
        if secrets.randbelow(count)==0: chosen=f
    return chosen

def pending(db):
    return db.execute("""SELECT dia,arquivo,md5,versao,origem,destino,estado,ref
        FROM fila JOIN revisao USING(dia)
        WHERE estado IN ('toque_recebido','incerto','conferido')""").fetchall()

def move(db,drive):
    for day,file_id,digest,version,src,dst,state,ref in pending(db):
        try:
            check((src,dst)==(drive.folder,env('CONFERIR_ID')),'Pastas divergentes')
            drive.review(file_id,digest,version,dst)
            db.execute("UPDATE fila SET estado='a_conferir' WHERE dia=?",(day,))
            print(ref,'movido para A conferir.', 'Toque incerto.' if state=='incerto' else '')
        except Exception as exc:
            print(ref,'movimento pendente, sem republicar.',type(exc).__name__)

def tick(db,mode,now):
    manual=mode=='PREVIA_AGORA'
    day='manual/'+env('PREVIA_ID') if manual else slot(now)
    if not day and now.hour==0 and now.minute<15:
        previous=now-dt.timedelta(days=1)
        for value in env('HORARIOS').split(','):
            t=value.strip()
            if t.startswith('23:') and 60+now.minute-int(t[-2:])<15:
                day=previous.date().isoformat()+'T'+t
                break
    if mode=='SIMULAR':
        print('Simulação sem rede. Horários',env('HORARIOS'),'janela',day)
        return
    setup(db)
    live=mode=='ATIVA'
    drive=None
    ref=os.getenv('LIBERAR_REF','')
    if live and ref:
        check(re.fullmatch('M[a-f0-9]{10}',ref),'Confira LIBERAR_REF')
        item=db.execute("SELECT dia FROM fila WHERE ref=? AND estado='a_conferir'",(ref,)).fetchone()
        if item:
            db.execute('BEGIN IMMEDIATE')
            try:
                db.execute('DELETE FROM revisao WHERE dia=?',item)
                db.execute('DELETE FROM fila WHERE dia=?',item)
                db.commit()
            except Exception:
                db.rollback()
                raise
            print(ref,'liberado para novo sorteio se estiver em Pendentes.')
    if live and pending(db):
        drive=connect_drive()
        move(db,drive)
    if not day:
        print('Fora da janela.',now.strftime('%H:%M'),'Brasília. Horários',env('HORARIOS')); return
    key=day
    if db.execute('SELECT 1 FROM agenda WHERE dia=?',(key,)).fetchone():
        print('Prévia já solicitada. Troque PREVIA_ID para repetir.' if manual else 'Horário já reservado.'); return
    if not manual:
        db.execute('INSERT INTO agenda VALUES(?)',(key,))
    if db.execute("""SELECT 1 FROM fila WHERE dia=? OR estado='preparando'
          OR (estado='incerto' AND dia NOT IN (SELECT dia FROM revisao))""",(day,)).fetchone():
        print('Horário usado ou pendência antiga. Confira a fila.'); return
    drive=drive or connect_drive()
    if not manual:
        print('Conferindo as pastas do Drive.',flush=True)
        drive.validate_folders(env('CONFERIR_ID'))
    print('Buscando MP4 em Pendentes.',flush=True)
    f=choose(db,drive)
    if not f:
        print('Sem MP4 elegível.'); return
    if not live:
        # Na prévia, apresente somente o item sorteado ao fluxo original.
        drive.videos=lambda: iter([f])
        print('Autenticando no PhoneGrid.',flush=True)
        phone=Phone()
        if manual:
            if not db.execute('INSERT OR IGNORE INTO agenda VALUES(?)',(key,)).rowcount: return
            print('Prévia única. Compartilhar bloqueado. Sem movimentar arquivos.',flush=True)
        run(db,drive,phone,'previa',day)
        return
    if not db.execute('SELECT 1 FROM identidade').fetchone():
        db.execute('INSERT INTO identidade VALUES(?,?,?)',(env('PERFIL'),env('PHONE_ID'),env('PASTA_ID')))
    with settings({'REUSAR_MP4':auto_mp4(f['md5Checksum'])}):
        try:
            run(db,drive,Phone(),REEL_MODE,day,selected=f)
        finally:
            if db.in_transaction: db.rollback()
            move(db,drive)

def main():
    configs=pages()
    if not configs: print('Agenda pausada.'); return
    check(os.path.ismount('/data'),'Monte o volume em /data')
    errors=False
    with open('/data/fila.lock','a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        for mode,cfg,path in configs:
            with settings(cfg):
                print('@'+cfg['PERFIL'],mode,flush=True)
                try:
                    with closing(sqlite3.connect(path,isolation_level=None)) as db:
                        tick(db,mode,dt.datetime.now(TZ))
                except HTTPError as exc:
                    errors=True
                    print('Interrompido.',http_detail(exc),flush=True)
                except Exception as exc:
                    errors=True
                    print('Interrompido.',str(exc) if type(exc)==RuntimeError else type(exc).__name__)
    if errors: raise SystemExit(1)

if __name__=='__main__': main()
