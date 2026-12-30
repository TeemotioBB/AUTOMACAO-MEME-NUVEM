"""Colagem no campo ativo de legenda do Instagram pelo Android do PhoneGrid."""
import base64
import contextlib
import hashlib
import os
from pathlib import Path
import re
import secrets

from services import check, PLAYER_MODES
from visao import FOCUS

ROOT=Path(__file__).resolve().parent
JAR_SHA256='f5c7ce4ec6c77ab11940b0828bea30acd395f9446bc6c76a369849e82d7486ae'
CHUNK=1400


def configured(mode,cover_first):
    option=os.getenv('COLAR_LEGENDA','NAO')
    check(option in ('NAO','EXATA','COM_REFERENCIA'),'Confira COLAR_LEGENDA.')
    if option!='NAO':
        check(mode in PLAYER_MODES and cover_first and os.getenv('VIA_PLAYER')=='SIM'
              and os.getenv('VIA_DOWNLOADS')=='SIM' and os.getenv('CAPA')=='PRIMEIRA',
              'Colagem exige previa ou publicar_reel, Downloads, player e capa PRIMEIRA antes da legenda.')
        check(not os.getenv('HASHTAGS','').strip(),'Para colar, coloque as hashtags na própria LEGENDA_REEL.')
    return option


def text(raw,marker,option):
    if raw=='@legenda-reel.txt':
        raw=(ROOT/'legenda-reel.txt').read_text(encoding='utf-8-sig')
    value=raw.replace('\r\n','\n').replace('\r','\n').strip()
    check(value and value!=marker,'Preencha LEGENDA_REEL para a colagem.')
    check(not re.search(r'\[#[^]]+\]\(https?://',value),
          'Em LEGENDA_REEL use a hashtag como texto, sem o link em Markdown.')
    if option=='COM_REFERENCIA': value+=' '+marker
    check(len(value)<=2200 and all(s.isprintable() or s in '\n\u200d\u200c' for s in value),
          'Confira os caracteres e o limite de 2200 na legenda, incluindo a referência se usada.')
    return value


def verify_jar():
    file=ROOT/'colar.jar'
    jar=file.read_bytes() if file.is_file() else b''
    check(hashlib.sha256(jar).hexdigest()==JAR_SHA256,
          'Colagem | Falta colar.jar ou a versão é incompatível. Atualize o Dockerfile e o pacote.')
    return jar


def _send(shell,path,raw):
    # O shell recebe apenas Base64. Nenhum trecho da legenda é executado.
    data=base64.b64encode(raw).decode('ascii')
    for offset in range(0,len(data),CHUNK):
        cmd=(f'umask 077; printf %s {data[offset:offset+CHUNK]} | base64 -d '
             f'{">" if offset==0 else ">>"} {path} && echo MPWROTE')
        try:
            written=shell(cmd)=='MPWROTE'
        except (RuntimeError,OSError):
            written=False
        check(written,'Colagem | Transferência temporária incompleta.')


def _run(shell,cmd):
    # Filtre a saída no aparelho. Não registre mensagens do Android, texto ou Base64.
    output=shell(cmd+" 2>&1 | grep -oE 'MPCLIP_[A-Z]+'")
    if not re.fullmatch('MPCLIP_[A-Z]+',output): return 'INCOMPATIBLE'
    return output[7:]


@contextlib.contextmanager
def session(shell,jar):
    if jar is None:
        yield None
        return
    folder='/data/local/tmp/mplegenda_'+secrets.token_hex(12)
    file=folder+'/colar.jar'
    runner=f'uiautomator runtest {file} -c br.piloto.Colar'
    print('Colagem | verificando o auxiliar do Android antes de abrir o vídeo.',flush=True)
    check(shell(f'umask 077; mkdir {folder} && echo MPDIR')=='MPDIR',
          'Colagem | Pasta temporária indisponível no aparelho.')
    try:
        _send(shell,file,jar)
        try:
            status=_run(shell,f'chmod 400 {file} && test "$(sha256sum {file} | cut -d " " -f1)" = '
                              f'{JAR_SHA256} && {runner}#testReady')
        except (RuntimeError,OSError):
            status='INCOMPATIBLE'
        check(status=='READY','Colagem | Android sem suporte ao auxiliar ou à área de transferência. '
              'Instagram não acionado.')
        print('Colagem | auxiliar disponível. Nenhuma colagem até abrir o campo.',flush=True)

        def paste(value,x,y):
            raw=value.encode('utf-8')
            path=folder+'/texto'
            _send(shell,path,raw)
            digest=hashlib.sha256(raw).hexdigest()
            # Os valores de x e y vêm do campo com foco identificado na leitura atual.
            cmd=(f'test "$(sha256sum {path} | cut -d " " -f1)" = {digest} && '
                 f'( {FOCUS} ) && {runner}#testPaste -e x {x:d} -e y {y:d} '
                 f'-e value "$(base64 < {path} | tr -d \'\\r\\n\')"')
            try:
                status=_run(shell,cmd)
            except (RuntimeError,OSError):
                raise RuntimeError('Colagem | Resposta perdida. Sem repetir o gesto.') from None
            reasons={'FIELD':'campo sem foco ou já preenchido','CHANGED':'o foco ou o campo mudou',
                     'DENIED':'o campo recusou a ação Colar','DIFFERENT':'texto colado sem confirmação integral',
                     'ERROR':'falha ao acessar a área de transferência ou o campo'}
            check(status=='OK','Colagem | '+reasons.get(status,'integridade, foco ou resposta sem confirmação')
                  +'. Sem repetir o gesto.')
        yield paste
    finally:
        try:
            cleaned=shell(f'rm -f {folder}/texto {file} && rmdir {folder} && echo MPCLEANCLIP')
        except (RuntimeError,OSError):
            cleaned=''
        if cleaned!='MPCLEANCLIP': print('Aviso | limpeza dos arquivos de colagem sem confirmação.',flush=True)
