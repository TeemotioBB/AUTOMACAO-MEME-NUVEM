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
JAR_SHA256='269ef208f7addb526d05e5ed12ba19e258694d8fb1c09feaa298d94a5971dabc'
CHUNK=1400


def entry_method():
    method=os.getenv('ENTRADA_LEGENDA','AUTO')
    check(method in ('AUTO','CAMPO','CTRL_V'),'Use ENTRADA_LEGENDA=AUTO, CAMPO ou CTRL_V.')
    return method


def configured(mode,cover_first):
    option=os.getenv('COLAR_LEGENDA','NAO')
    check(option in ('NAO','EXATA','COM_REFERENCIA'),'Confira COLAR_LEGENDA.')
    if option!='NAO':
        entry_method()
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


# Só estes códigos fixos podem aparecer nos erros do Railway.
ERRORS={
    'PERM':'falha ao proteger o arquivo temporário',
    'HASH':'sha256sum ausente ou sem acesso ao arquivo',
    'JAR':'arquivo colar.jar diferente após transferência',
    'TEXT':'arquivo da legenda diferente após transferência',
    'LAUNCHER':'app_process indisponível no Android',
    'LOAD':'o Android não carregou a classe do auxiliar',
    'START':'o processo Android terminou sem devolver o estado',
    'OUTPUT':'resposta do Android vazia ou em formato inesperado',
    'VERSION':'a tecla Colar requer Android 7 ou superior',
    'IDENTITY':'identidade de execução não reconhecida no celular',
    'ARGUMENT':'parâmetros da cópia inválidos',
    'SOURCE':'falha ao ler a legenda UTF-8 no aparelho',
    'INTERFACE':'interface da área de transferência incompatível',
    'SERVICE':'serviço da área de transferência indisponível',
    'DENIEDSERVICE':'acesso ao serviço da área de transferência negado',
    'WRITE':'falha do Android ao copiar a legenda',
    'DENIEDWRITE':'o Android recusou a gravação na área de transferência',
    'READ':'falha ao conferir o conteúdo copiado',
    'DENIEDREAD':'o Android recusou a leitura de conferência',
    'NOREAD':'cópia sem confirmação de leitura no Android',
    'CHANGED':'a área de transferência mudou',
    'DIFFERENT':'o texto da área de transferência diverge da legenda',
    'INPUT':'comando de teclado do Android indisponível',
    'FOCUS':'Instagram sem foco',
    'CLAIM':'o aparelho não reservou uma tentativa única de colagem',
    'KEY':'tecla enviada sem confirmação do Android',
    'TRANSPORT':'falha de comunicação com o PhoneGrid',
    'UIINIT':'não foi possível iniciar o controle de campos do Android',
    'UICONNECT':'Android não confirmou a conexão para preencher o campo',
    'UIFIELD':'Android interrompeu o acesso ao campo',
    'NOFIELD':'campo ativo indisponível no Android',
    'FIELD':'campo de legenda sem foco, protegido ou incompatível',
    'POSITION':'o campo ativo mudou de posição',
    'OCCUPIED':'o campo de legenda já contém texto',
    'LABEL':'o campo ativo não foi reconhecido como legenda',
    'UNSUPPORTED':'o campo não oferece a ação de definir texto',
    'REFUSED':'o campo recusou o preenchimento direto',
}


# Quando o processo Android morre, mostra a causa. O stack trace de exceção não
# tratada vai para o logcat, não para a saída do app_process. Não contém a legenda.
DIAG=(
    'diag() { { echo "rc=$rc sdk=$(getprop ro.build.version.sdk)"; '
    'printf "%s\\n" "$msg" | head -n 6; '
    'logcat -d -t 400 -s AndroidRuntime:E 2>/dev/null | '
    'grep -E "Exception|Error|br\\.piloto|FATAL|[[:space:]]at " | tail -n 30; '
    '} | cut -c1-400 | sed "s/^/MPDIAG /"; }; '
)


def _status(shell,cmd):
    try:
        output=shell(cmd)
    except (RuntimeError,OSError):
        return 'TRANSPORT'
    # O comando só devolve um código. Ignore avisos do shell, mas nunca
    # aceite marcadores repetidos ou imprima conteúdo bruto do aparelho.
    for line in re.findall(r'^MPDIAG (.*)$',output,re.M)[:40]:
        print('Colagem | diagnóstico |',line.strip(),flush=True)
    result=re.findall(r'^MPCLIP_([A-Z]+)\s*$',output,re.M)
    return result[0] if len(result)==1 else 'OUTPUT'


def _error(status,phase):
    code=status if status in ERRORS else 'OUTPUT'
    return f'Colagem | {phase} | {code} | {ERRORS[code]}.'


def _command(tag,digest,shortcut=None,point=None):
    # Caminhos, hash e operações controlados localmente. A legenda nunca
    # aparece como argumento de app_process ou do comando de teclado.
    folder='/data/local/tmp/'+tag
    direct=shortcut in ('PROBE','CAMPO')
    operation='Colar copy' if shortcut is None else 'Colar verify'
    before=''
    coords=''
    if direct:
        operation='Campo probe'
        if shortcut=='CAMPO':
            check(isinstance(point,tuple) and len(point)==2 and
                  all(type(n) is int and 0<=n<100000 for n in point),
                  'Legenda | campo sem posição válida.')
            operation='Campo fill'
            coords=f' {point[0]} {point[1]}'
            before=f'( {FOCUS} ) || fail FOCUS; mkdir tecla 2>/dev/null || fail CLAIM; '
    keyboard='' if direct else 'command -v input >/dev/null || fail INPUT; '
    common='fail() { echo "MPCLIP_$1"; exit 0; }; '
    start=(
        f'cd {folder} || {{ echo MPCLIP_PERM; exit 0; }}; '
        'command -v app_process >/dev/null || fail LAUNCHER; '
        f'{keyboard}'
        'chmod 400 colar.jar texto || fail PERM; '
        'verify() { h=$(sha256sum < "$1" 2>/dev/null) || fail HASH; '
        'test "${h%% *}" = "$2" || fail "$3"; }; '
        f'verify colar.jar {JAR_SHA256} JAR; verify texto {digest} TEXT; '
        f'{before}'
        'msg=$(CLASSPATH="$PWD/colar.jar" app_process /system/bin '
        f'br.piloto.{operation} {tag} "$PWD/texto"{coords} 2>&1); rc=$?; '
        'case "$msg" in *ClassNotFoundException*|*NoClassDefFoundError*) fail LOAD;; esac; '
        'test "$rc" = 0 || { diag; fail START; }; '
        's=$(printf "%s\\n" "$msg" | grep -E "^MPCLIP_[A-Z]+$"); '
    )
    if direct:
        return common+DIAG+start+'echo "$s"'
    start+=('case "$s" in MPCLIP_MATCHCTRL|MPCLIP_MATCHPASTE) ;; '
            'MPCLIP_*) echo "$s"; exit 0;; *) fail OUTPUT;; esac; ')
    if shortcut is None:
        # No Android 12 keycombination existe, mas pode não marcar Ctrl no evento V.
        return (common+DIAG+start+'if [ "$s" = MPCLIP_MATCHCTRL ] && input --help 2>&1 | grep -q keycombination; '
                'then echo MPCLIP_CTRL; else echo MPCLIP_PASTE; fi')
    check(shortcut in ('CTRL','PASTE'),'Comando de colagem inválido.')
    key='input keyboard keycombination 113 50' if shortcut=='CTRL' else 'input keyevent 279'
    # O diretório de uso único impede uma segunda tecla até se um pedido
    # inteiro for reenviado pelo transporte. Nunca tente os dois comandos.
    guard='ig || fail FOCUS; '
    return (common+DIAG+f'ig() ( {FOCUS} ); '+guard+start
            +'mkdir tecla 2>/dev/null || fail CLAIM; '+guard
            +key+' >/dev/null 2>&1 && echo MPCLIP_SENT || fail KEY')


@contextlib.contextmanager
def session(shell,jar,caption):
    if jar is None:
        yield None
        return
    tag='mplegenda_'+secrets.token_hex(12)
    folder='/data/local/tmp/'+tag
    raw=caption.encode('utf-8')
    digest=hashlib.sha256(raw).hexdigest()
    method=entry_method()
    print('Legenda | preparando entrada no Android antes de abrir o vídeo |',method,flush=True)
    check(shell(f'umask 077; mkdir {folder} && echo MPDIR')=='MPDIR',
          'Colagem | Pasta temporária indisponível no aparelho.')
    try:
        _send(shell,folder+'/colar.jar',jar)
        _send(shell,folder+'/texto',raw)
        if method!='CAMPO':
            shortcut=_status(shell,_command(tag,digest))
            # Somente na preparação, antes de agir em qualquer campo. Nunca
            # troque o gesto após uma tentativa ou uma resposta incerta.
            if method=='AUTO' and shortcut=='NOREAD':
                print('Colagem | NOREAD | sem Ctrl+V. Verificando a entrada direta.',flush=True)
                method='CAMPO'
            else:
                check(shortcut in ('CTRL','PASTE'),_error(shortcut,'cópia')+' Instagram não acionado.')
                name='Ctrl+V' if shortcut=='CTRL' else 'tecla Colar'
                print('Colagem | cópia integral conferida no Android |',name,flush=True)
        if method=='CAMPO':
            ready=_status(shell,_command(tag,digest,'PROBE'))
            check(ready=='READY',_error(ready,'preparação do campo')+' Instagram não acionado.')
            shortcut='CAMPO'
            name='preenchimento direto'
            print('Legenda | conexão com o Android confirmada. Entrada direta no campo.',flush=True)
        attempted=False

        def paste(value,point=None):
            nonlocal attempted
            check(not attempted and value==caption,'Colagem | tentativa repetida ou legenda diferente.')
            attempted=True
            status=_status(shell,_command(tag,digest,shortcut,point))
            expected='FILLED' if shortcut=='CAMPO' else 'SENT'
            check(status==expected,_error(status,'campo')+' Sem repetir o gesto.')
            print('Legenda |',name,'| um único comando. Conferindo o texto no Instagram.',flush=True)

        yield paste
    finally:
        try:
            cleaned=shell(f'rmdir {folder}/tecla 2>/dev/null; '
                          f'rm -f {folder}/texto {folder}/colar.jar && rmdir {folder} && echo MPCLEANCLIP')
        except (RuntimeError,OSError):
            cleaned=''
        if cleaned!='MPCLEANCLIP': print('Aviso | limpeza dos arquivos de colagem sem confirmação.',flush=True)
