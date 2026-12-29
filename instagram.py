"""Adaptador experimental para a interface Android em português ou inglês."""
import base64, gzip, io, os, re, secrets, time, unicodedata, zlib
import xml.etree.ElementTree as ET
from services import check, is_video_document

APP='com.instagram.android'
# Telas do Android que o Instagram pode abrir para escolher a capa.
PICKERS={p+n for p in ('com.android.','com.google.android.')
         for n in ('providers.media.module','photopicker','documentsui')}

def label(n):
    return [n.get(k,'').strip().casefold() for k in ('text','content-desc')]

def find(nodes,words,ids=()):
    return [n for n in nodes if n.get('enabled')=='true' and
            (set(label(n)) & set(words) or n.get('resource-id','').split('/')[-1] in ids)]

def unique(nodes,step):
    check(len(nodes)==1,'Revise a tela de '+step+' (alvos encontrados '+str(len(nodes))+')')
    return nodes[0]

def plain(text):
    """O comando input text do Android só digita caracteres simples."""
    text=unicodedata.normalize('NFKD',text).encode('ascii','ignore').decode()
    return ' '.join(re.sub(r'[^a-zA-Z0-9 ._#!?,-]','',text).split())

def bounds(n):
    b=list(map(int,re.findall(r'-?\d+',n.get('bounds',''))))
    return b if len(b)==4 else [0,0,0,0]

def screen_size(nodes):
    return max(bounds(n)[2] for n in nodes),max(bounds(n)[3] for n in nodes)

def captions(nodes):
    return [n for n in nodes if n.get('class','').endswith(('EditText','AutoCompleteTextView')) and
            ('caption' in n.get('resource-id','') or any('legenda' in t or 'caption' in t for t in label(n)))]

SHARE=['compartilhar','share','compartilhar reel','share reel']

def first_photo(nodes):
    """Primeira miniatura da grade, de cima para baixo e da esquerda para a direita."""
    w,h=screen_size(nodes)
    def tile(n):
        x1,y1,x2,y2=bounds(n)
        return (w*.15<=x2-x1<=w*.6 and y2-y1>=w*.15 and y1>h*.08 and
                (n.get('clickable')=='true' or n.get('class','').endswith('ImageView')))
    tiles=[n for n in nodes if tile(n)]
    named=[n for n in tiles if re.search('thumb|grid_item|gallery',n.get('resource-id',''))]
    tiles=named or tiles
    check(tiles,'Nenhuma foto reconhecida no rolo da câmera')
    return min(tiles,key=lambda n:(bounds(n)[1],bounds(n)[0]))

def tick(nodes):
    """Botão de confirmação (✓) no topo da tela."""
    found=find(nodes,['concluir','concluído','pronto','done','ok','salvar','save'])
    if not found:
        w,h=screen_size(nodes)
        found=[n for n in nodes if n.get('clickable')=='true' and
               (bounds(n)[0]+bounds(n)[2])/2>w*.75 and (bounds(n)[1]+bounds(n)[3])/2<h*.15]
    return unique(found,'confirmação da capa')

# O XML pode ser maior que a resposta de exeCommand. O primeiro transporte
# usa gzip e Base64. Se falhar, uma nova captura fica disponível em blocos.
MAX_XML=1024*1024
BLOCK=672
MAX_BLOCKS=16

class ScreenError(Exception):
    """Mensagem controlada, sem o XML ou a saída bruta do aparelho."""

def capture_command(path,chunked):
    option='--compressed ' if chunked else ''
    cleanup='rm -f "$f"' if chunked else 'rm -f "$f" "$f.bin"'
    send=f'head -c {BLOCK} "$f.bin"' if chunked else 'cat "$f.bin"'
    # Alguns clientes de exeCommand só aceitam comandos em uma linha.
    return (
        f'umask 077; f={path}; trap \'{cleanup}\' EXIT; '
        f'msg=$(uiautomator dump {option}"$f" 2>&1); '
        'if [ ! -s "$f" ]; then case "$msg" in '
        '*idle*) echo MPERR:IDLE ;; '
        '*[Pp]ermission*|*SecurityException*) echo MPERR:PERMISSION ;; '
        '*[Nn]ull*|*root*) echo MPERR:ROOT ;; '
        '*"not found"*) echo MPERR:UNAVAILABLE ;; '
        '*) echo MPERR:EMPTY ;; esac; '
        f'elif [ "$(wc -c < "$f")" -gt {MAX_XML} ]; then echo MPERR:LARGE; '
        'else if gzip -c < "$f" > "$f.bin" 2>/dev/null; then fmt=G; '
        'else fmt=X; cat "$f" > "$f.bin" || exit 1; fi; '
        'echo "MPUI:$fmt:$(wc -c < "$f.bin"):0:"; '
        f'{send} | base64; echo :MPEND; fi'
    )

def unpack_block(raw,index):
    errors={'IDLE':'tela em movimento', 'PERMISSION':'permissão negada ao UIAutomator',
            'ROOT':'janela sem raiz acessível', 'EMPTY':'UIAutomator sem arquivo',
            'UNAVAILABLE':'UIAutomator indisponível', 'LARGE':'XML acima de 1 MiB'}
    if not raw: raise ScreenError('resposta vazia do PhoneGrid')
    error=re.search(r'MPERR:([A-Z]+)',raw)
    if error: raise ScreenError(errors.get(error[1],'falha na captura'))
    header=re.search(r'MPUI:([GX]):\s*(\d{1,8}):(\d{1,3}):',raw)
    if not header or int(header[3])!=index or raw.count('MPUI:')!=1:
        raise ScreenError('resposta da captura sem cabeçalho válido')
    data,stop,_=raw[header.end():].partition(':MPEND')
    if not stop: raise ScreenError('resposta da captura cortada')
    try:
        payload=base64.b64decode(''.join(data.split()),validate=True)
    except ValueError:
        raise ScreenError('bloco de tela inválido') from None
    return header[1],int(header[2]),payload

def parse_screen(fmt,payload):
    if fmt=='G':
        try:
            with gzip.GzipFile(fileobj=io.BytesIO(payload)) as source:
                xml=source.read(MAX_XML+1)
        except (OSError,EOFError,zlib.error):
            raise ScreenError('captura compactada incompleta ou inválida') from None
    else:
        xml=payload
    if len(xml)>MAX_XML: raise ScreenError('XML acima de 1 MiB')
    if b'<!DOCTYPE' in xml or xml.count(b'<hierarchy')!=1:
        raise ScreenError('hierarquia da tela ausente ou ambígua')
    # Isole a hierarquia de eventuais mensagens do sistema. Nunca complete
    # tags ausentes nem aproveite parte de uma tela para decidir um toque.
    start=xml.index(b'<hierarchy')
    end=xml.find(b'</hierarchy>',start)
    if end<0: raise ScreenError('XML de tela incompleto')
    try:
        root=ET.fromstring(xml[start:end+len(b'</hierarchy>')])
    except ET.ParseError as exc:
        line,col=exc.position
        raise ScreenError(f'XML inválido na linha {line}, coluna {col}') from None
    if root.tag!='hierarchy': raise ScreenError('hierarquia inválida')
    nodes=[n for n in root.iter('node') if n.get('package') in {APP}|PICKERS]
    if not nodes: raise ScreenError('Instagram não está visível na janela atual')
    return nodes

class Instagram:
    def __init__(self,phone,user):
        self.shell=phone.shell
        self.user=user
    def _capture(self,chunked):
        path='/data/local/tmp/meme_'+secrets.token_hex(8)+'.xml'
        try:
            fmt,size,data=unpack_block(self.shell(capture_command(path,chunked)),0)
            if not 0<size<=MAX_XML: raise ScreenError('tamanho de captura inválido')
            if chunked:
                if size>BLOCK*MAX_BLOCKS: raise ScreenError('captura acima do limite de blocos')
                parts=[data]
                if len(data)!=min(size,BLOCK): raise ScreenError('primeiro bloco incompleto')
                for index in range(1,(size+BLOCK-1)//BLOCK):
                    cmd=(f'echo MPUI:{fmt}:{size}:{index}:; '
                         f'dd if={path}.bin bs={BLOCK} skip={index} count=1 2>/dev/null | base64; '
                         'echo :MPEND')
                    code,total,part=unpack_block(self.shell(cmd),index)
                    if code!=fmt or total!=size or len(part)!=min(BLOCK,size-index*BLOCK):
                        raise ScreenError('bloco de tela incompleto ou divergente')
                    parts.append(part)
                data=b''.join(parts)
            if len(data)!=size: raise ScreenError('captura incompleta')
            return parse_screen(fmt,data)
        except (OSError,RuntimeError):
            raise ScreenError('falha de comunicação com exeCommand') from None
        finally:
            if chunked:
                try:
                    self.shell(f'rm -f {path}.bin')
                except (OSError,RuntimeError):
                    print('Aviso. Não foi possível confirmar a remoção da captura temporária.')

    def screen(self,step='Instagram'):
        for attempt in (1,2):
            time.sleep(3 if attempt==1 else 2)
            try:
                return self._capture(chunked=attempt==2)
            except ScreenError as exc:
                print(f'Tela | {step} | tentativa {attempt}/2 | {exc}',flush=True)
                if attempt==2:
                    raise RuntimeError(f'Falha ao ler a tela de {step}. {exc}.') from None
    def tap(self,node):
        b=list(map(int,re.findall(r'-?\d+',node.get('bounds',''))))
        check(len(b)==4 and 0<=b[0]<b[2] and 0<=b[1]<b[3],'Botão fora da tela')
        self.shell(f'input tap {(b[0]+b[2])//2} {(b[1]+b[3])//2}')
    def profile(self):
        self.shell('monkey -p '+APP+' -c android.intent.category.LAUNCHER 1')
        nodes=self.screen('abertura do Instagram')
        self.tap(unique(find(nodes,['perfil','profile','seu perfil','your profile'],['profile_tab']),'aba de perfil'))
        nodes=self.screen('perfil')
        check(find(nodes,['editar perfil','edit profile']),'Perfil próprio não confirmado')
        title=unique(find(nodes,[],['action_bar_title','action_bar_title_text','profile_header_username','action_bar_title_username']),'usuário')
        check(self.user in label(title) or '@'+self.user in label(title),'Conta divergente')
        return nodes
    def cover(self,nodes):
        def choose(screen,words,step):
            self.tap(unique(find(screen,words),step))
            return self.screen(step)
        nodes=choose(nodes,['editar capa','edit cover'],'editar capa')
        nodes=choose(nodes,['adicionar do rolo da câmera','adicionar da galeria','add from camera roll','add from gallery'],'rolo da câmera')
        self.tap(first_photo(nodes))
        # Pode haver uma tela de recorte antes do ✓ de "Editar capa".
        for _ in range(3):
            nodes=self.screen('confirmação da capa')
            if find(nodes,SHARE): return nodes
            self.tap(tick(nodes))
        nodes=self.screen('retorno da capa')
        check(find(nodes,SHARE),'Capa não confirmada')
        return nodes
    def advance(self):
        """Da tela do vídeo, toca em Avançar até chegar em "Novo reel"."""
        for _ in range(5):
            nodes=self.screen('avançar para Novo reel')
            if captions(nodes): return nodes
            forward=find(nodes,['avançar','next'])
            choices=find(nodes,['reel','reels','criar reel','create reel'])
            self.tap(unique(forward or choices,'avançar'))
        raise RuntimeError('Tela "Novo reel" não encontrada')
    def write_caption(self,nodes,text):
        field=unique(captions(nodes),'legenda')
        current=field.get('text','')
        if current==text: return nodes
        check(current.casefold().startswith(('escreva uma legenda','write a caption')) or
              current.casefold() in ('','legenda','caption') or field.get('showing-hint')=='true',
              'Verifique texto pré-existente na legenda')
        self.tap(field)
        time.sleep(2)
        self.shell("input text '"+text.replace(' ','%s')+"'")
        nodes=self.screen('legenda digitada')
        done=find(nodes,['ok','concluir','concluído','done'])
        if done:
            self.tap(unique(done,'confirmar legenda'))
        elif 'mInputShown=true' in self.shell('dumpsys input_method | grep mInputShown || true'):
            self.shell('input keyevent 4')
        else:
            return nodes
        return self.screen('Novo reel com legenda')
    def prepare(self,uri,caption,cover_name=None):
        if is_video_document(uri):
            check(os.getenv('MODO')=='previa' and not cover_name,'Documento permitido só em prévia sem capa')
        else:
            check(re.fullmatch(r'content://media/external(?:_primary)?/video/media/\d+',uri),'Vídeo inválido')
        text=plain(caption)
        if text!=caption: print('Legenda sem acentos/emojis:',text,flush=True)
        print("Instagram | conferindo perfil.",flush=True)
        self.profile()
        print("Instagram | perfil conferido. Abrindo o vídeo.",flush=True)
        result=self.shell('am start -a android.intent.action.SEND -t video/mp4 --eu android.intent.extra.STREAM '+uri+' --grant-read-uri-permission -p '+APP+' 2>&1')
        check(not re.search(r'exception|permission denial|error:|error type',result,re.I),
              'O Android recusou a abertura do vídeo no Instagram.')
        nodes=self.advance()
        nodes=self.write_caption(nodes,text)
        self.cover(nodes)
        return self.button(caption)
    def button(self,caption):
        nodes=self.screen('conferência da legenda')
        check(any(n.get('text')==plain(caption) for n in captions(nodes)),'Legenda divergente')
        return unique(find(nodes,SHARE),'compartilhar')
    def confirm(self,marker):
        # Nunca confirme pela prévia ou pelo simples toque em Compartilhar.
        time.sleep(30)
        nodes=self.profile()
        tab=unique(find(nodes,['reels','aba reels','reels tab'],['reels_tab','clips_tab']),'aba Reels')
        self.tap(tab)
        nodes=self.screen('grade de Reels')
        cells=[n for n in nodes if n.get('resource-id','').split('/')[-1] in
               ('clips_grid_item_image','clips_grid_item','media_grid_item_thumbnail','image_button') and n.get('clickable')=='true']
        check(cells,'Grade não reconhecida')
        self.tap(cells[0])
        nodes=self.screen('Reel publicado')
        more=find(nodes,['mais','more','ver mais','see more','… mais','… more'])
        if len(more)==1 and 'caption' in more[0].get('resource-id',''):
            self.tap(more[0])
            nodes=self.screen('legenda publicada')
        check(any(self.user in label(n) or '@'+self.user in label(n) for n in nodes),'Autor não confirmado')
        check(any(marker in n.get('text','').split() and 'caption' in n.get('resource-id','')
                  and n.get('class')!='android.widget.EditText' for n in nodes),'Reel sem confirmação. Confira o perfil')
