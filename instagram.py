"""Adaptador experimental para a interface Android em português ou inglês."""
import base64, gzip, io, os, re, secrets, time, unicodedata, zlib
import xml.etree.ElementTree as ET
import visao
from services import phase, measured_screen
from services import (check, is_video_document, ScreenAdvisor, DOCUMENT_BASE, REEL_MODE,
                      PLAYER_MODES, reel_authorization, auto_preview)

APP='com.instagram.android'
PLAYER='com.android.gallery3d'
FILES={'com.android.documentsui','com.google.android.documentsui'}
# Filtre no aparelho. O nome de outras janelas não deve ir para os logs.
PLAYER_FOCUS=(
    f"focus=$({visao.WINDOW_FOCUS}); "
    "test \"$(echo \"$focus\" | grep -c 'mCurrentFocus=')\" = 1 && "
    r"""echo "$focus" | grep -Eq '[[:space:]]com\.android\.gallery3d/(com\.android\.gallery3d)?\.app\.MovieActivity([[:space:]}]|$)'""")
PLAYER_PAUSE=('sleep 1; '+PLAYER_FOCUS+
              ' && input keyevent KEYCODE_MEDIA_PAUSE && echo MPPaused || echo MPNoPause')
TYPEABLE_CAPTION=re.compile(r'[a-zA-Z0-9 ._#!?,_-]+')

def label(n):
    return [n.get(k,'').strip().casefold() for k in ('text','content-desc')]

def find(nodes,words,ids=()):
    return [n for n in nodes if n.get('enabled')=='true' and
            (set(label(n)) & set(words) or n.get('resource-id','').split('/')[-1] in ids)]

def unique(nodes,step):
    check(len(nodes)==1,'Revise a tela de '+step+' (alvos encontrados '+str(len(nodes))+')')
    return nodes[0]

# Um SEND restrito ao Instagram ainda pode exibir o seletor do Android.
RESOLVERS={'android','com.android.intentresolver','com.google.android.intentresolver',
           'com.android.systemui','com.android.internal.app'}
REEL_NAMES={'reel','reels','instagram reels','reels do instagram','instagram, reels',
            'criar reel','create reel'}
REEL_TITLES={'novo reel','new reel','novo vídeo do reels','new reels','editar reel','edit reel'}
SEND='-a android.intent.action.SEND -t video/mp4'

def reel_component(output):
    """Aceita só um destino de compartilhamento de Reels anunciado pelo app instalado."""
    targets=set()
    for line in output.splitlines():
        component=line.strip()
        if not re.fullmatch(r'com\.instagram\.android/(?:\.|com\.instagram\.)[\w.$]+',component,re.ASCII):
            continue
        cls=component.rsplit('.',1)[-1]
        if re.fullmatch(r'(?:ShareHandlerActivity\$)?(?:Reels?|Clips?)Share(?:Handler|Receiver|Target)?Activity',cls):
            targets.add(component)
    return next(iter(targets)) if len(targets)==1 else None

def feed_visible(nodes):
    # Um botão Reels na navegação inferior abre o consumo de vídeos.
    home=find(nodes,['início','página inicial','home'],['feed_tab','home_tab','tab_home'])
    story=find(nodes,['seu story','seus stories','sua história','your story'])
    profile=find(nodes,['perfil','profile','seu perfil','your profile'],['profile_tab'])
    return bool((home and (profile or story)) or (story and profile)
                or any(n.get('selected')=='true' for n in home))

def is_resolver(nodes):
    return bool(any(n.get('package') in ('com.android.intentresolver','com.google.android.intentresolver')
                    for n in nodes)
                or (find(nodes,['bluetooth']) and find(nodes,['quick share']))
                or find(nodes,[],['resolver_list','resolver_list_container','resolver_grid',
                               'chooser_list','resolver_drawer_layout','profile_pager','button_once'])
                or find(nodes,['abrir com','open with','compartilhar com','share with','complete action using']))

def video_editor(nodes):
    tools=(('áudio','audio'),('texto','text'),('voz','voiceover','voice'),
           ('legendas','captions'),('figurinhas','stickers'))
    return sum(bool(find(nodes,words)) for words in tools)>=2

def next_buttons(nodes):
    return [n for n in nodes if n.get('enabled')=='true' and any(
        re.fullmatch(r'(?:avançar|next)(?:\s*(?:→|➜|➔|>))?',text) for text in label(n))]

FIRST_RECENT='PRIMEIRA'


def cover_first():
    if os.getenv('VIA_DOWNLOADS')!='SIM' or os.getenv('CAPA')!=FIRST_RECENT:
        return False
    ordem=os.getenv('ORDEM_REEL','CAPA_PRIMEIRO')
    check(ordem in ('CAPA_PRIMEIRO','LEGENDA_PRIMEIRO'),'Confira ORDEM_REEL.')
    return ordem=='CAPA_PRIMEIRO'


EDIT_COVER={'editar capa','edit cover'}
CAMERA_ROLL={'adicionar do rolo da câmera','adicionar do rolo da camera',
             'adicionar da galeria','add from camera roll','add from gallery'}
RECENTS={'recentes','recents','recent'}
CAPTION_HINTS={'legenda','caption','escreva uma legenda e adicione hashtags',
               'escreva uma legenda','adicione uma legenda','write a caption',
               'write a caption and add hashtags','add a caption'}

CAPTION_TITLES={'editar legenda','adicionar legenda','escrever legenda','edit caption',
                'add caption','write caption','legenda','caption'}
OTHER_INPUT=re.compile(r'search|pesquis|comment|coment.rio|direct_|message|mensagem|'
                       r'location|localiza|username|password|passcode|senha|login|two_factor',re.I)


def caption_hint(text):
    clean=' '.join(text.casefold().split()).rstrip('.… ')
    return clean in CAPTION_HINTS


def editable(n):
    return (n.get('editable')=='true' or
            n.get('class','').endswith(('EditText','AutoCompleteTextView','TextInputEditText')))


def caption_mark(n):
    return (any(caption_hint(s) for s in label(n)+[n.get('hint','')]) or
            bool(re.search(r'(?:^|_)(?:caption|legenda)(?:_|$)',player_id(n),re.I)))


def caption_matches(n,caption):
    # O Instagram pode exibir o valor somente na descrição de acessibilidade.
    text=n.get('text','')
    return bool(caption) and (text==caption or (not text and n.get('content-desc')==caption))


def caption_fields(nodes,caption):
    # Algumas versões expõem um rótulo clicável antes de abrir a entrada real.
    enabled=[n for n in nodes if n.get('enabled')=='true' and n.get('visible-to-user')!='false']
    fields=[n for n in enabled if editable(n) and (caption_mark(n) or caption_matches(n,caption))]
    if not fields and find(nodes,REEL_TITLES):
        fields=[n for n in enabled if caption_matches(n,caption)
                or any(caption_hint(s) for s in label(n)+[n.get('hint','')])]
    if os.getenv('MODO') in PLAYER_MODES and len({n.get('text','') for n in fields})==1:
        return same_control(fields)
    return fields


def checked_caption(nodes,caption):
    field=unique(caption_fields(nodes,caption),'legenda preenchida')
    check(caption_matches(field,caption),'Legenda divergente. Confira o texto no Instagram.')


def check_empty_caption(n):
    text=n.get('text','').strip()
    check(not text or caption_hint(text) or n.get('showing-hint')=='true',
          'Verifique texto pré-existente na legenda.')
    desc=n.get('content-desc','').strip()
    check(not desc or caption_hint(desc) or desc.casefold() in CAPTION_TITLES or caption_hint(text),
          'Legenda | Descrição do campo inesperada. Texto preservado.')
    check(n.get('password')!='true' and not OTHER_INPUT.search(player_id(n)+' '+n.get('hint','')),
          'Legenda | Campo de outra finalidade. Digitação cancelada.')


def bounds(node):
    match=re.fullmatch(r'\[(\d+),(\d+)\]\[(\d+),(\d+)\]',node.get('bounds',''))
    if match:
        left,top,right,bottom=map(int,match.groups())
        if left<right and top<bottom: return left,top,right,bottom

def visible_boxes(nodes):
    return [(n,box) for n in nodes if n.get('visible-to-user')!='false'
            and (box:=bounds(n)) is not None]

VIDEO_VIEWS={'android.widget.VideoView','android.view.SurfaceView','android.view.TextureView'}
PLAYER_LAYOUTS={'android.widget.FrameLayout','android.widget.LinearLayout','android.widget.RelativeLayout',
                'android.view.View','android.view.ViewGroup','com.android.internal.policy.DecorView'}

def player_id(n):
    return n.get('resource-id','').rsplit('/',1)[-1]

def share_labels(n):
    """Normalização só para o menu do player. Preserve nomes de arquivos e legendas."""
    values=set()
    for s in label(n):
        s=re.sub(r'[\u200b-\u200f\u202a-\u202e\u2066-\u2069\ufeff]','',s)
        s=re.sub(r'[\s,:()·•|–—-]+',' ',s).strip(' .…')
        s=re.sub(r' (?:botão|botao|button)$','',s)
        s=re.sub(r'^(?:compartilhar (?:com|via|usando)|share (?:with|via)) (?:o app |o |the app )?','',s)
        if s: values.add(s)
    return values

REEL_DESTINATIONS=REEL_NAMES|{'instagram reel','reels instagram','reel instagram','reel do instagram'}
MORE_DESTINATIONS={'ver tudo','ver mais','ver todos','ver mais opções','mostrar tudo','mostrar todos',
                   'see all','see more','show all','view all'}
CHOOSER_LABELS={'selecione um app','selecione um aplicativo','escolha um app','choose an app','select an app'}

def share_matches(nodes,words):
    return [n for n in nodes if n.get('enabled')=='true' and bounds(n)
            and (names:=share_labels(n)) and names<=words]

def player_shortcut(nodes):
    default=find(nodes,[],['default_activity_button'])
    check(len(default)<=1,'Mais de um atalho padrão no player.')
    if default:
        button=default[0]
        labels=set().union(*(share_labels(n) for n in button.iter('node')
                             if n.get('visible-to-user')!='false'))
        generic={'instagram','compartilhar com','share with','compartilhar','share'}
        if labels&REEL_DESTINATIONS and labels<=REEL_DESTINATIONS|generic: return button,None
        # Um ícone sem nome nunca autoriza um toque simples.
        anonymous=labels<=generic
        print('Player | atalho padrão', 'sem destino específico' if anonymous else 'outro destino',flush=True)
        return None,button if anonymous else None
    labelled=share_matches(nodes,REEL_DESTINATIONS)
    return (unique(labelled,'atalho Reels no player') if labelled else None),None

def chooser_rows(nodes):
    # Só o seletor nativo do Gallery3D tem o comportamento de ocultar o favorito.
    lists=[n for n in nodes if n.get('package')==PLAYER and n.get('class')=='android.widget.ListView'
           and bounds(n) and (share_labels(n)&CHOOSER_LABELS or
                              any(item.get('resource-id')=='android:id/list_item' for item in n.iter('node')))]
    if len(lists)!=1: return None,[]
    view=lists[0]
    rows=[n for n in view.iter('node') if n in nodes and n.get('resource-id')=='android:id/title'
          and n.get('enabled')=='true' and bounds(n)]
    return view,sorted(rows,key=lambda n:bounds(n)[1])

def inspect_shortcut_command(button):
    # No seletor nativo, manter o atalho pressionado mostra o favorito na lista.
    # CANCEL evita enviar um toque curto mesmo se o gesto não abrir essa lista.
    l,t,r,b=bounds(button)
    point=f'{(l+r)//2} {(t+b)//2}'
    return (PLAYER_FOCUS+' || { echo MPNoFocus; exit 0; }; '
            "input 2>&1 | grep -Eq 'motionevent .*CANCEL' || { echo MPNoCancel; exit 0; }; "
            f"trap 'input motionevent CANCEL {point} >/dev/null 2>&1' EXIT; "
            f'input motionevent DOWN {point} && sleep 1.3 && input motionevent CANCEL {point} '
            '&& { trap - EXIT; echo MPInspected; }')

def download_item(nodes,name):
    """Exija um título completo em Downloads mesmo se a grade encurtar o nome na tela."""
    check(not any(n.get('class')=='android.widget.EditText' or player_id(n) in
                  {'button1','button2','button3','alertTitle','action_mode_close_button'} for n in nodes),
          'Downloads com busca, diálogo ou seleção ativa. Nenhum arquivo aberto.')
    headers=[b for n,b in visible_boxes(nodes) if player_id(n)!='title'
             and any(re.fullmatch(r'(?:(?:arquivos em|files in) )?["“]?downloads?["”]?',s) for s in label(n))]
    check(headers,'A pasta Downloads não foi confirmada no app Arquivos.')
    titles=[n for n in nodes if player_id(n)=='title']
    matches=[n for n in titles if n.get('text')==name]
    print('Downloads | títulos visíveis',len(titles),'| nome completo encontrado',len(matches),flush=True)
    check(len(matches)==1,'Downloads sem um único nome exato para o MP4. Nenhum arquivo aberto.')
    item=matches[0]
    box=bounds(item)
    check(box and item.get('enabled')=='true' and any(b[3]<=box[1] for b in headers),
          'Posição do título do vídeo em Downloads não confirmada.')
    return item

def check_player_controls(nodes):
    ids={player_id(n) for n in nodes}
    video=sum(n.get('class') in VIDEO_VIEWS for n in nodes)
    print('Player | elementos',len(nodes),'| áreas de vídeo',video,
          '| surface_view',int('surface_view' in ids),'| raiz do filme',int('movie_view_root' in ids),
          '| caixas',len(visible_boxes(nodes)),'| layouts',sum(n.get('class') in PLAYER_LAYOUTS for n in nodes),
          '| clicáveis',sum(n.get('clickable')=='true' for n in nodes),flush=True)
    check(nodes and all(n.get('package')==PLAYER for n in nodes),'Janela do Gallery3D não confirmada.')
    text=' '.join(s for n in nodes for s in label(n) if s)
    check(not re.search(r"can[’']?t play|cannot play|unable to play|não (?:foi |é )?possível reproduzir"
                        r"|erro (?:ao|de) reprodu|vídeo incompatível",text),
          'O player informou erro ao reproduzir o MP4. Confira manualmente o mesmo arquivo em Downloads.')
    check(not ids.intersection({'button1','button2','button3','alertTitle','message','parentPanel',
                                'buttonPanel','alert_dialog','contentPanel','permission_allow_button'})
          and not any(n.get('class','').endswith(('Dialog','EditText')) for n in nodes),
          'Janela de aviso sobre o vídeo. Confira o player no aparelho.')

def player_center(nodes,shell):
    """Escolhe um único centro com base na tela atual, sem coordenadas do print."""
    boxes=visible_boxes(nodes)
    video=[(n,b) for n,b in boxes if player_id(n)=='surface_view' or n.get('class') in VIDEO_VIEWS]
    roots=[(n,b) for n,b in boxes if player_id(n)=='movie_view_root']
    if video or roots:
        method='vídeo' if video else 'raiz do filme'
        areas=video or roots
        check(all(n.get('enabled')=='true' for n,_ in areas),'Área do player desativada.')
        centers={((l+r)//2,(t+b)//2) for _,(l,t,r,b) in areas}
        check(len(centers)==1,'Mais de uma área possível no player.')
        x,y=centers.pop()
    else:
        # Algumas versões publicam apenas os contêineres em tela cheia.
        # Confira o tamanho lógico atual e recuse painéis pequenos ou com ações.
        check(boxes and all(n.get('class') in PLAYER_LAYOUTS and n.get('clickable')!='true'
                            and n.get('enabled')=='true' and not any(label(n)) for n in nodes),
              'O player não expôs uma área de vídeo ou uma janela vazia reconhecível.')
        sizes=re.findall(r'(?im)^\s*(Physical|Override) size:\s*(\d{2,5})x(\d{2,5})\s*$',shell('wm size'))
        dims={key.lower():(int(w),int(h)) for key,w,h in sizes}
        size=dims.get('override') or dims.get('physical')
        check(size,'Tamanho da tela do Android indisponível.')
        frames={(l,t,r,b) for _,(l,t,r,b) in boxes for w,h in {size,size[::-1]}
                if l<=w*.05 and t<=h*.12 and w*.95<=r<=w and h*.88<=b<=h}
        check(frames,'Janela do player sem tamanho compatível com a tela.')
        l,t,r,b=max(frames,key=lambda p:(p[2]-p[0])*(p[3]-p[1]))
        x,y=(l+r)//2,(t+b)//2
        method='janela em tela cheia'
    for n,(l,t,r,b) in boxes:
        if l<=x<r and t<=y<b and n.get('class') not in VIDEO_VIEWS and player_id(n) not in ('surface_view','movie_view_root'):
            check(n.get('clickable')!='true' and n.get('class') not in ('android.widget.Button','android.widget.ImageButton'),
                  'Controle sobre o centro do vídeo. Toque cancelado.')
    print('Player | centro identificado via',method,flush=True)
    return x,y

# Normalize apenas rótulos da interface. Nunca altere a legenda nem o nome do MP4.
CROP_LABELS={'cortar imagem do perfil','cortar foto do perfil','cortar para o perfil',
             'crop profile picture','crop profile image','crop for profile'}
COVER_DANGEROUS=re.compile(
    r'compartilhar|publicar|rascunho|descartar|excluir|enviar|permitir|comprar|cancelar|'
    r'\b(?:share|publish|post|send|delete|discard|allow|buy|save draft|cancel)\b|'
    r'(?:^|_)(?:share|publish|post|send|delete|discard|draft|cancel|save|confirm|done)(?:_|$)')


def cover_word(value):
    text=unicodedata.normalize('NFKD',value.casefold().replace('\u200b',' '))
    text=''.join(ch for ch in text if unicodedata.category(ch) not in ('Mn','Cf'))
    text=' '.join(text.split()).strip(' .…:,+→›')
    text=re.sub(r'^(?:botao|button)[:, ]+','',text)
    text=re.sub(r'[,. :]+(?:toque duas vezes para ativar|double tap to activate)$','',text)
    text=re.sub(r'[,. :]+(?:botao|button)$','',text)
    return text.strip(' .…:,+→›')


def cover_words(n):
    return {s for value in (*label(n),n.get('hint','')) if (s:=cover_word(value))}


def cover_find(nodes,labels):
    wanted={cover_word(v) for v in labels}
    return [n for n,_ in visible_boxes(nodes) if n.get('enabled')=='true' and cover_words(n)&wanted]


def contains_control(parent,child):
    """Uma caixa maior não prova parentesco. Exija a relação no XML do Android."""
    if parent is child or not len(parent): return False
    box,inner=bounds(parent),bounds(child)
    return bool(box and inner and box[0]<=inner[0] and box[1]<=inner[1]
                and box[2]>=inner[2] and box[3]>=inner[3]
                and any(item is child for item in parent.iter('node')))


def passive_layout(n,target,other=None):
    """Reconheça só agrupadores estruturais, sem ação própria, que contêm o alvo."""
    if (n.get('enabled')!='true'
            or n.get('class') not in PLAYER_LAYOUTS|{'androidx.constraintlayout.widget.ConstraintLayout',
                                             'androidx.recyclerview.widget.RecyclerView',
                                             'android.widget.ScrollView'}
            or any(n.get(a)=='true' for a in ('clickable','long-clickable','checkable','editable'))
            or bounds(n)==bounds(target) or not contains_control(n,target)):
        return False
    rid=player_id(n).casefold()
    if re.search(r'cancel|discard|delete|remove|close|send|publish|_button$|_btn$',rid): return False
    words=cover_words(n)
    if other is not None and contains_control(n,other):
        # Um pai comum pode descrever as duas ações, inclusive "draft" no id.
        return not words or words<=SHARE_LABELS|DRAFT_LABELS or words in (
            {'salvar rascunho, compartilhar'},{'save draft, share'})
    return not words and not re.search(r'draft|(?:^|_)share$|post_button',rid)


def action_id(n):
    # O prefixo da tela não é o nome da ação. Preserve share_button, delete etc.
    return re.sub(r'^(?:clips_|reel_)?share_sheet_', '',player_id(n).casefold())


def roll_label(text):
    return bool(re.fullmatch(
        r'(?:adicionar|selecionar|escolher|importar)(?: (?:uma )?(?:foto|imagem|capa))? '
        r'(?:(?:a partir )?(?:do|no) rolo d[ae] camera|(?:a partir )?da galeria|da biblioteca de fotos)'
        r'|(?:add|choose|select|import)(?: (?:a )?(?:photo|image|cover))? from (?:the )?'
        r'(?:camera roll|gallery|photo library)',text))


def cover_state(nodes):
    visual_guard(nodes)
    check(not feed_visible(nodes) and not next_buttons(nodes),
          'Capa | O Instagram saiu da edição da capa. Nenhum toque.')
    if (publish_screen(nodes) or cover_find(nodes,REEL_TITLES|SHARE_LABELS|DRAFT_LABELS|{'publicar','post'})
            or any(editable(n) for n in nodes)):
        return 'novo reel'
    if cover_find(nodes,RECENTS):
        check(not cover_find(nodes,EDIT_COVER|CROP_LABELS),'Capa | Editar capa e Recentes sobrepostos.')
        return 'recentes'
    if cover_find(nodes,EDIT_COVER|CROP_LABELS): return 'editar capa'
    if any(player_id(n) in ('gallery_grid','gallery_item','camera_roll_item') for n in nodes):
        return 'outro álbum'
    return 'indefinida'


def checked_edit_cover(nodes,choices):
    button=unique(same_control(choices),'editar capa em Novo reel')
    x,y=center(button)
    for n,(l,t,r,b) in visible_boxes(nodes):
        if l<=x<r and t<=y<b:
            if passive_layout(n,button): continue
            info=' '.join([action_id(n),*cover_words(n)])
            check(not COVER_DANGEROUS.search(info) and n.get('enabled')!='false'
                  and (n.get('clickable')!='true' or n in choices
                       or (not cover_words(n) and contains_control(n,button))),
                  'Capa | Outra ação sobre Editar capa. Toque cancelado.')
    return button


def roll_target(nodes,attempt):
    """Identifique o controle em Editar capa. Não toque usando coordenadas do print."""
    state=cover_state(nodes)
    boxes=visible_boxes(nodes)
    titles=same_control(cover_find(nodes,EDIT_COVER))
    crops=cover_find(nodes,CROP_LABELS)
    w=max((r for _,(_,_,r,_) in boxes),default=0)
    h=max((b for _,(_,_,_,b) in boxes),default=0)
    labelled=[]
    ids=[]
    footer=[]
    blocked=[]
    for n,(l,t,r,b) in boxes:
        words=cover_words(n)
        rid=player_id(n).casefold()
        cx,cy=center(n)
        low=w>=160 and h>w and cy>=.69*h and .22*w<=cx<=.78*w and b-t<=.16*h
        wide=low and l<=.16*w and r>=.84*w and .055*w<=b-t<=.22*w
        named=any(roll_label(s) for s in words)
        by_id=bool(re.search(r'(?:^|_)(?:(?:add|choose|select|pick|open)(?:_photo)?_(?:from_)?'
                             r'(?:camera_roll|gallery)|(?:camera_roll|gallery)_(?:picker_)?button)(?:_button)?$',rid))
        # O texto do botão às vezes está separado em dois filhos acessíveis.
        if not named and wide and n.get('clickable')=='true' and not words:
            pieces=[cover_word(child.get('text') or child.get('content-desc',''))
                    for child in n.iter('node') if child is not n and child.get('visible-to-user')!='false']
            named=roll_label(' '.join(s for s in pieces if s))
        if n.get('enabled')!='true':
            if named or by_id: blocked.append(n)
            continue
        if named: labelled.append(n)
        elif low and by_id and (not words or words<={'galeria','gallery','rolo da camera','camera roll'}):
            ids.append(n)
        elif wide and n.get('clickable')=='true' and not words:
            footer.append(n)
    recognized=same_control(labelled+ids)
    footer=same_control(footer)
    print(f'Capa | leitura {attempt} | tela {state} | elementos {len(boxes)} | título {len(titles)}'
          f' | recorte {len(crops)} | rolo {len(recognized)} | rodapé sem texto {len(footer)}'
          f' | desativados {len(blocked)}',flush=True)
    if state!='editar capa': return state,None,None
    if blocked: return state,None,'desativado'
    check(len(recognized)<=1,'Capa | Mais de um destino para o rolo da câmera. Nenhum toque.')
    source=None
    if recognized:
        target=recognized[0]
        source='rótulo' if target in labelled else 'identificador'
    elif len(footer)==1 and len(titles)==1 and crops and os.getenv('MODO')=='previa':
        # Só na prévia, com dois marcadores do print e uma segunda leitura estável.
        if center(titles[0])[1]>.22*h or not any(
                bounds(titles[0])[3]<center(n)[1]<.55*h for n in crops):
            return state,None,None
        target=footer[0]
        source='rodapé'
    else:
        return state,None,None
    x,y=center(target)
    check(not titles or y>max(bounds(n)[3] for n in titles),
          'Capa | Posição do rolo da câmera incompatível com o título.')
    for n,(l,t,r,b) in boxes:
        if passive_layout(n,target): continue
        if source=='rodapé':
            left,top,right,bottom=bounds(target)
            if left<=(l+r)/2<=right and top<=(t+b)/2<=bottom:
                check(not cover_words(n) and not COVER_DANGEROUS.search(player_id(n).casefold()),
                      'Capa | Botão do rodapé com informação incompatível. Nenhum toque.')
        if not (l<=x<r and t<=y<b): continue
        words=cover_words(n)
        info=' '.join([action_id(n),*words])
        check(not COVER_DANGEROUS.search(info) and n.get('enabled')!='false',
              'Capa | Ação conflitante ou desativada no botão do rolo. Nenhum toque.')
        if source=='rodapé':
            check(not words and not re.search(r'crop|trim|upload|remove|close|permission|next|delete|share',info)
                  and (n.get('clickable')!='true' or bounds(n)==bounds(target)),
                  'Capa | O botão sem texto tem outro controle sobre ele. Nenhum toque.')
        elif n is not target and n.get('clickable')=='true' and words and n not in labelled+ids:
            raise RuntimeError('Capa | Outro controle sobre o rolo da câmera. Nenhum toque.')
    return state,target,source


def first_recent_photo(nodes):
    # Exija a célula superior esquerda abaixo do título. Se ela estiver
    # ausente ou for uma câmera/vídeo, não avance para outra posição.
    header=unique(same_control(cover_find(nodes,RECENTS)),'álbum Recentes')
    title=bounds(header)
    check(title and header.get('visible-to-user')!='false','Posição de Recentes indisponível')
    boxes=visible_boxes(nodes)
    width=max(b[2] for _,b in boxes)
    candidates={}
    for n,box in boxes:
        left,top,right,bottom=box
        w,h=right-left,bottom-top
        if not (left<=width*.06 and title[3]-width*.04<=top<=title[3]+width*.16
                and width*.20<=w<=width*.53 and .70*w<=h<=2.15*w): continue
        info=' '.join(label(n)+[n.get('resource-id','').casefold()])
        photo=(n.get('class','').endswith('ImageView') or n.get('clickable')=='true'
               or re.search(r'foto|photo|imagem|image|thumbnail|gallery_item',info))
        if photo and n.get('enabled')=='true': candidates[box]=n
    check(candidates,'Primeira miniatura de Recentes não identificada. Nenhuma imagem escolhida.')
    # A imagem e seu contêiner podem representar a mesma miniatura.
    box=min(candidates,key=lambda b:(b[1],b[0]))
    x1,y1,x2,y2=box
    for left,top,right,bottom in candidates:
        check(abs(left+right-x1-x2)<=width*.08 and abs(top+bottom-y1-y2)<=width*.08,
              'Primeira miniatura ambígua. Confira Recentes.')
    for n,(left,top,right,bottom) in boxes:
        if x1<=(left+right)/2<=x2 and y1<=(top+bottom)/2<=y2:
            info=' '.join(label(n)+[n.get('resource-id','').casefold()])
            duration=any(re.fullmatch(r'(?:\d+:)?\d{1,2}:\d{2}',value) for value in label(n))
            check(not duration and not re.search(r'v[ií]deo|\bc[aâ]mera\b|camera_button|\.mp4\b',info),
                  'Primeiro item de Recentes pode ser câmera ou vídeo. Confira a foto.')
    return candidates[box]

def cover_done(nodes):
    check(cover_state(nodes)=='editar capa','A tela atual não é a confirmação da capa')
    done=cover_find(nodes,{'concluir','concluído','pronto','done','ok','confirmar',
                           'confirm','salvar','save','✓','✔'})
    done.extend(n for n in find(nodes,[],['action_bar_button_done','done_button','confirm_button','save_button'])
                if n not in done)
    if not done and os.getenv('MODO') in PLAYER_MODES:
        # Em algumas versões o visto não tem texto. Só aceite o controle
        # clicável à direita do título dentro da própria barra de Editar capa.
        title=bounds(unique(same_control(cover_find(nodes,EDIT_COVER)),'título de Editar capa'))
        check(title and (cover_find(nodes,CROP_LABELS) or any(roll_label(s) for n in nodes for s in cover_words(n))),
              'Confirmação de capa sem contexto suficiente')
        boxes=visible_boxes(nodes)
        width=max(b[2] for _,b in boxes)
        cy=(title[1]+title[3])/2
        done=[n for n,(l,t,r,b) in boxes if l>=max(title[2],.75*width) and t<=cy<=b
              and r-l<=.25*width and b-t<=.25*width and n.get('enabled')=='true'
              and n.get('clickable')=='true' and not any(label(n))]
    return unique(same_control(done) if done and any(any(label(n)) for n in done) else done,'confirmação de capa')

# O XML pode ser maior que a resposta de exeCommand. O primeiro transporte
# usa gzip e Base64. Se falhar, uma nova captura fica disponível em blocos.
MAX_XML=1024*1024
BLOCK=672
MAX_BLOCKS=16
FAST_BLOCK=6*BLOCK

class ScreenError(Exception):
    """Mensagem controlada, sem o XML ou a saída bruta do aparelho."""

class _ShortTransfer(ScreenError):
    pass

class PlayerBlocked(ScreenError):
    """O comando de revelar os controles não pôde ser confirmado."""

class OpeningBusy(RuntimeError):
    """Somente a abertura do Instagram esgotou as leituras por falta de estabilidade."""

class MissingRoot(ScreenError):
    """A leitura da janela ativa não retornou a raiz de acessibilidade."""


# Só as etapas de criação por Downloads. Nunca repita um gesto ou use esse
# caminho para a leitura que autoriza o toque final em Compartilhar.
CREATION_READS=frozenset({
    'Novo reel','editar capa','rolo da câmera','abertura de Recentes',
    'seleção da capa','retorno da capa','entrada da legenda',
    'visto da legenda','retorno da legenda','conferência da legenda',
})


def windows_filter():
    """Reduza o XML do UIAutomator no próprio aparelho antes de transferir.

    O serializador AOSP escapa '<' nos atributos. Separe as tags sem usar
    awk ou instalar ferramentas no Android. Guarde o envelope para conferir
    foco e sobreposições, sem títulos ou nós de outras janelas.
    """
    return (
        r"""sed 's/ title="[^"]*"//g;s/</\n/g' "$f" | ( """
        # Versões antigas podem ignorar --windows e só devolver <hierarchy>.
        'keep=1; while IFS= read -r s || [ -n "$s" ]; do case "$s" in '
        r"""'window '*) keep=0; case "$s" in *' active="true"'*' focused="true"'*' type="TYPE_APPLICATION"'*) keep=1;; esac;; """
        r"""'/window>'*|'displays>'*|'display '*) keep=0;; """
        r"""'node '*|'/node>'*) [ "$keep" = 1 ] || continue; """
        r"""case "$s" in '/node>'*|*' package="com.instagram.android"'*) ;; *) exit 1;; esac;; """
        r"""'hierarchy '*|'/hierarchy>'*|'/display>'*|'/displays>'*) ;; """
        r"""''|'?xml '*) continue;; *) exit 1;; esac; """
        r"""printf '<%s' "$s"; done ) > "$f.ig" || { echo MPERR:MIXED; exit 0; }; """
        'mv "$f.ig" "$f" || { echo MPERR:FILTER; exit 0; }; '
    )


def reveal_player(x,y):
    # A barra pode sumir em 2,5 s. Faça o toque, a pausa e a captura na
    # mesma chamada ao Android. Uma releitura do XML nunca repete o toque.
    return (PLAYER_FOCUS+' || { echo MPERR:FOCUS; exit 0; }; '
            f'input tap {x:d} {y:d} || {{ echo MPERR:TAP; exit 0; }}; '
            'sleep 0.2; input keyevent KEYCODE_MEDIA_PAUSE || true; ')

def capture_command(path,chunked,detailed=False,*,windows=False,guarded=False,block=BLOCK):
    option='--windows ' if windows else '--compressed ' if chunked and not detailed else ''
    cleanup='rm -f "$f"' if chunked else 'rm -f "$f" "$f.bin"'
    if windows: cleanup+=' "$f.ig"'
    # FOCUS também usa a variável f. O subshell protege o caminho temporário.
    define=('ig() ( '+visao.FOCUS+' ); ' if guarded or windows else '')
    before=('ig || { sleep 2; ig || { echo MPERR:NOTIG; exit 0; }; }; ' if define else '')
    after=('ig || { echo MPERR:CHANGED; exit 0; }; ' if define else '')
    filtered=windows_filter() if windows else ''
    send=f'head -c {block} "$f.bin"' if chunked else 'cat "$f.bin"'
    end='echo :MPEND'
    if chunked and not windows and os.getenv('OTIMIZAR')=='SIM':
        end=f'if [ "$(wc -c < "$f.bin")" -le {block} ] && rm -f "$f.bin"; then echo :MPDEL; else echo :MPEND; fi'
    # Alguns clientes de exeCommand só aceitam comandos em uma linha.
    return (
        f'umask 077; f={path}; trap \'{cleanup}\' EXIT; '
        f'{define}{before}msg=$(uiautomator dump {option}"$f" 2>&1); {after}'
        'if [ ! -s "$f" ]; then case "$msg" in '
        '*[Pp]ermission*|*SecurityException*) echo MPERR:PERMISSION ;; '
        '*idle*) echo MPERR:IDLE ;; '
        '*[Nn]ull*[Rr]oot*|*[Rr]oot*[Nn]ull*) echo MPERR:ROOT ;; '
        '*NullPointerException*) echo MPERR:NULL ;; '
        '*"not found"*) echo MPERR:UNAVAILABLE ;; '
        '*) echo MPERR:EMPTY ;; esac; '
        f'elif [ "$(wc -c < "$f")" -gt {MAX_XML} ]; then echo MPERR:LARGE; '
        f'else {filtered}if gzip -c < "$f" > "$f.bin" 2>/dev/null; then fmt=G; '
        'else fmt=X; cat "$f" > "$f.bin" || exit 1; fi; '
        'echo "MPUI:$fmt:$(wc -c < "$f.bin"):0:"; '
        f'{send} | base64; {end}; fi'
    )

def unpack_block(raw,index):
    errors={'IDLE':'tela em movimento', 'PERMISSION':'permissão negada ao UIAutomator',
            'NULL':'erro interno do UIAutomator', 'EMPTY':'UIAutomator sem arquivo',
            'NOTIG':'Instagram sem foco confirmado antes da leitura',
            'CHANGED':'Instagram perdeu o foco durante a leitura',
            'MIXED':'janela mista ou formato de janelas incompatível',
            'FILTER':'falha ao filtrar a janela do Instagram',
            'UNAVAILABLE':'UIAutomator indisponível', 'LARGE':'XML acima de 1 MiB'}
    if not raw: raise ScreenError('resposta vazia do PhoneGrid')
    error=re.search(r'MPERR:([A-Z]+)',raw)
    if error and error[1]=='ROOT':
        raise MissingRoot('janela sem raiz acessível')
    if error and error[1]=='FOCUS':
        raise PlayerBlocked('MovieActivity fora de foco ou foco indisponível. Toque central cancelado')
    if error and error[1]=='TAP':
        raise PlayerBlocked('O Android não confirmou o toque no centro do vídeo')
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

def ordinary_window(xml):
    if b'<!DOCTYPE' in xml or b'<displays' in xml or xml.count(b'<hierarchy')!=1:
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
    return root


def instagram_window(xml):
    """Valide o documento inteiro. Nunca procure a primeira hierarquia por texto."""
    if b'<!' in xml: raise ScreenError('XML de janelas inesperado')
    try:
        root=ET.fromstring(xml)
    except (ET.ParseError,ValueError,LookupError):
        raise ScreenError('XML de janelas inválido ou incompleto') from None
    if root.tag=='hierarchy':
        # Em versões sem suporte, --windows pode ser ignorado pelo comando.
        source='janela única'
        tree=root
    elif root.tag=='displays':
        if any(d.tag!='display' for d in root):
            raise ScreenError('formato dos monitores não reconhecido')
        displays=[d for d in root if d.get('id')=='0']
        windows=list(root.iter('window'))
        active=[w for w in windows if w.get('active')=='true']
        focused=[w for w in windows if w.get('focused')=='true']
        if (len(displays)!=1 or len(active)!=1 or active!=focused or active[0] not in displays[0]
                or active[0].get('type')!='TYPE_APPLICATION' or active[0].find('window') is not None):
            raise ScreenError('janela ativa e foco não coincidem em um único aplicativo')
        if any(w.get('type')=='TYPE_ACCESSIBILITY_OVERLAY' for w in windows):
            raise ScreenError('sobreposição de acessibilidade na tela')
        trees=active[0].findall('hierarchy')
        if len(trees)!=1:
            raise ScreenError('janela focada sem hierarquia única')
        tree=trees[0]
        source='janela ativa e focada'
    else:
        raise ScreenError('formato da leitura alternativa não reconhecido')
    if len(tree)==0:
        raise ScreenError('janela focada sem elementos acessíveis')
    if any(n.tag!='node' or n.get('package')!=APP for n in tree.iter() if n is not tree):
        raise ScreenError('janela do Instagram não isolada')
    print('Tela | leitura alternativa |',source,'do Instagram',flush=True)
    return tree


def parse_screen(fmt,payload,allow_resolver=False,player=False,downloads=False,*,windows=False):
    if fmt=='G':
        try:
            with gzip.GzipFile(fileobj=io.BytesIO(payload)) as source:
                xml=source.read(MAX_XML+1)
        except (OSError,EOFError,zlib.error):
            raise ScreenError('captura compactada incompleta ou inválida') from None
    else:
        xml=payload
    if len(xml)>MAX_XML: raise ScreenError('XML acima de 1 MiB')
    if windows:
        if allow_resolver or player or downloads: raise ScreenError('leitura alternativa fora do Instagram')
        root=instagram_window(xml)
    else:
        root=ordinary_window(xml)
    all_nodes=[n for n in root.iter('node') if n.get('visible-to-user')!='false']
    packages={n.get('package') for n in all_nodes if n.get('package')}
    if packages & {'com.android.permissioncontroller','com.google.android.permissioncontroller'}:
        raise ScreenError('janela de permissão do Android. Confira as permissões no aparelho')
    if downloads:
        if len(packages)==1 and packages<=FILES and all(n.get('package') in FILES for n in all_nodes):
            return all_nodes
        raise ScreenError('app Arquivos do Android não confirmado em Downloads')
    if player:
        if packages=={PLAYER}: return all_nodes
        if allow_resolver and packages and packages<=RESOLVERS|{PLAYER}: return all_nodes
        raise ScreenError('player ou menu do Gallery3D não identificado')
    if allow_resolver and packages and packages<=RESOLVERS:
        return all_nodes
    if visao.enabled() and packages!={APP}: raise ScreenError('janela do Instagram não isolada')
    nodes=[n for n in all_nodes if n.get('package')==APP]
    if not nodes:
        if packages & RESOLVERS: raise ScreenError('janela do sistema em primeiro plano')
        raise ScreenError('Instagram não está visível na janela atual')
    return nodes


def editor_pair(nodes):
    return bool(find(nodes,['editar vídeo','editar video','edit video']) and next_buttons(nodes))


def publish_screen(nodes):
    return bool(find(nodes,['compartilhar','compartilhar reel','share','share reel','publicar','post',
                            'salvar rascunho','save draft'],['share_button','publish_button','post_button']))


def visual_guard(nodes):
    visao.safe_nodes(nodes)
    check(not any(player_id(n) in {'button1','button2','button3','alertTitle','message','dialog_root'}
                  or n.get('class','').endswith('Dialog') for n in nodes),
          'Visão | Janela de aviso. Nenhum toque permitido.')


def center(node):
    box=bounds(node)
    check(box,'Controle fora da tela.')
    l,t,r,b=box
    return (l+r)//2,(t+b)//2


def same_control(items):
    """Só una rótulo e botão se um único ponto central atingir todas as caixas."""
    if len(items)<2: return items
    boxes=[bounds(n) for n in items]
    if not all(boxes): return items
    smallest=min(items,key=lambda n:(bounds(n)[2]-bounds(n)[0])*(bounds(n)[3]-bounds(n)[1]))
    x,y=center(smallest)
    # Contenção e alinhamento, sem unir botões vizinhos que apenas se encostam.
    for l,t,r,b in boxes:
        if abs(x-(l+r)/2)>.23*(r-l) or abs(y-(t+b)/2)>.23*(b-t): return items
    return [smallest]


# Somente indicadores do teclado são lidos pelo shell. O dump não volta ao servidor.
IME_VISIBLE=r'(^|[[:space:]])(mInputShown|mIsInputViewShown|mInputViewShown|mInputViewStarted)=true([[:space:]]|$)'
IME_HIDDEN=r'(^|[[:space:]])(mInputShown|mIsInputViewShown|mInputViewShown)=false([[:space:]]|$)'


def caption_entry(nodes):
    """Depois de tocar na legenda, distinga foco explícito, campo personalizado e tela em transição."""
    visual_guard(nodes)
    check(not feed_visible(nodes) and not next_buttons(nodes) and not find(nodes,RECENTS|CAMERA_ROLL),
          'Legenda | O Instagram saiu do campo de legenda.')
    visible=[n for n in nodes if n.get('enabled')=='true' and bounds(n) and n.get('visible-to-user')!='false']
    inputs=[n for n in visible if editable(n)]
    focused=[n for n in visible if n.get('focused')=='true']
    hints=[n for n in visible if any(caption_hint(v) for v in label(n)+[n.get('hint','')])]
    print('Legenda | editáveis',len(inputs),'| com foco',len(focused),'| rótulos',len(hints),flush=True)
    check(not any(OTHER_INPUT.search(player_id(n)+' '+n.get('hint','')) for n in inputs+focused),
          'Legenda | Outro campo ativo. Digitação cancelada.')
    check(len(inputs)<=1 and len(focused)<=1,'Legenda | Mais de uma entrada possível. Nenhum texto digitado.')
    page=bool(find(nodes,REEL_TITLES))
    title=bool(find(nodes,CAPTION_TITLES))
    if focused:
        field=focused[0]
        check(not inputs or field is inputs[0],'Legenda | Foco em outro controle.')
        check_empty_caption(field)
        if not caption_mark(field) and not title:
            check(editable(field),'Legenda | Foco em outro controle.')
            return 'ime'
        return 'foco' if editable(field) else 'teclado'
    if inputs:
        field=inputs[0]
        check_empty_caption(field)
        if caption_mark(field) or title:
            return 'teclado'
        return 'ime'
    # Em uma tela composta, o texto pode continuar sendo um TextView mesmo com o teclado aberto.
    possible=[n for n in visible if caption_mark(n)
              and not (set(label(n)) & CAPTION_TITLES and not editable(n) and not n.get('hint'))]
    for field in possible:
        check_empty_caption(field)
    marked=[n for n in possible if n in hints]
    matches=same_control(marked or possible)
    check(len(matches)<=1,'Legenda | Mais de um controle de legenda. Digitação cancelada.')
    if matches and (page or title or hints):
        return 'teclado'
    return 'ime'


def caption_command(caption,proof):
    """No aparelho, confira o foco imediatamente antes da única tentativa de digitação."""
    check(TYPEABLE_CAPTION.fullmatch(caption),'Legenda incompatível com o teclado do Android.')
    check(proof in ('teclado','ime','foco'),'Confirmação de legenda inválida.')
    ime=''
    if proof!='foco':
        ime=('k=$(dumpsys input_method 2>/dev/null | grep -E "mInputShown=|mIsInputViewShown=|mInputViewShown=|mInputViewStarted="); '
             f'if ! echo "$k" | grep -Eq \'{IME_VISIBLE}\'; then '
             f'if echo "$k" | grep -Eq \'{IME_HIDDEN}\'; then echo MPCAPCLOSED; else echo MPCAPUNKNOWN; fi; '
             'exit 0; fi; ')
    if proof=='ime':
        # Exija o dono e a dica da entrada atual do teclado se o XML não identifica o campo.
        ime+=('e=$(dumpsys input_method 2>/dev/null | grep -A 12 -E "^[[:space:]]*mInputEditorInfo[:=]"); '
              'test "$(echo "$e" | grep -c mInputEditorInfo)" = 1 && '
              r'''echo "$e" | grep -Eq 'packageName=com\.instagram\.android([[:space:],]|$)' && '''
              r'''echo "$e" | grep -Eiq 'hintText=(escreva uma legenda|adicione uma legenda|write a caption|add a caption)' '''
              '|| { echo MPCAPNOHINT; exit 0; }; ')
    return (ime+visao.FOCUS+' || { echo MPCAPFOCUS; exit 0; }; '
            "input text '"+caption.replace(' ','%s')+"' && echo MPCAPTYPED")


DONE_LABELS={'concluir','concluido','pronto','done','ok','confirmar','confirm','salvar','save','✓','✔'}
DONE_IDS={'action_bar_button_done','done_button','confirm_button','save_button'}
BAD_TICK=re.compile(r'compartilhar|publicar|enviar|rascunho|excluir|cancelar|fechar|descartar|'
                    r'share|send|delete|discard|draft|close|cancel|publish|post_button|more_options|menu_button|'
                    r'(?:^|_)(?:back|up|exit|remove|dismiss|overflow|next|post)(?:_|$)',re.I)


def check_tick_point(boxes,header,done,candidates,step):
    """Diferencie a barra que contém o visto de uma segunda ação sobre o ícone."""
    x,y=center(done)
    # O Android pode listar um botão e, dentro dele, um rótulo menor.
    # same_control só confirma a geometria. Duas ações irmãs continuam ambíguas.
    for item in candidates:
        check(item is done or contains_control(item,done) or contains_control(done,item),
              step+' | Confirmações independentes no mesmo ponto. Nenhum toque.')
    direct=any(item.get('clickable')=='true' and (item is done or contains_control(item,done))
               and (cover_words(item)&DONE_LABELS or player_id(item) in DONE_IDS)
               for item in candidates)
    toolbar=False
    for n,(l,t,r,b) in boxes:
        if not (l<=x<r and t<=y<b): continue
        words=cover_words(n)
        parent=contains_control(n,done)
        reason=None
        if n.get('enabled')!='true':
            reason='elemento desativado'
        elif (editable(n) or n.get('checkable')=='true' or
              (n.get('clickable')=='true' and n.get('scrollable')=='true')):
            reason='controle de outra finalidade'
        elif BAD_TICK.search(action_id(n)):
            reason='identificador de outra ação'
        elif words-DONE_LABELS:
            reason='rótulo de outra ação'
        elif n is done:
            continue
        elif n.get('clickable')=='true':
            # Um rótulo pode ser filho do botão pequeno que também foi reconhecido.
            if n in candidates and parent: continue
            # A barra pode receber toques no fundo. Só aceite a exceção se o
            # visto for ele próprio clicável, identificado e filho da mesma
            # barra que contém o título. Sobreposição geométrica não basta.
            if (direct and parent and not words and contains_control(n,header)
                    and not n.get('class','').endswith('Button')
                    and not re.search(r'(?:^|_)(?:button|btn)(?:_|$)',action_id(n))):
                toolbar=True
                continue
            reason='outro controle clicável'
        elif (n.get('class','').endswith('Button') or words) and not (
                parent or contains_control(done,n)):
            reason='outro botão ou rótulo'
        if reason:
            relation='alvo' if n is done else 'pai' if parent else 'filho' if contains_control(done,n) else 'sobreposto'
            print(step,'| visto bloqueado |',reason,'|',relation,(l,t,r,b),flush=True)
            raise RuntimeError(step+' | Ação incompatível sobre o visto. Nenhum toque.')
    if toolbar:
        print(step,'| título e visto na mesma barra clicável. Visto identificado.',flush=True)


def top_confirmation(nodes,titles,step):
    """O visto deve ser único e alinhado ao título, inclusive se não tiver texto."""
    header=unique(same_control(cover_find(nodes,titles)),'título de '+step)
    box=bounds(header)
    boxes=visible_boxes(nodes)
    width=max(b[2] for _,b in boxes)
    cy=(box[1]+box[3])/2
    check(width>=160 and cy<=width*.45,step+' | Título fora do cabeçalho.')
    candidates=[]
    for n,(l,t,r,b) in boxes:
        if l<max(box[2],width*.72) or not t<=cy<=b or r-l>width*.27 or b-t>width*.27:
            continue
        words=cover_words(n)
        rid=player_id(n)
        if n.get('enabled')!='true': continue
        if words&DONE_LABELS or rid in DONE_IDS or (not words and n.get('clickable')=='true'):
            candidates.append(n)
    distinct=same_control(candidates)
    print(step,'| controles de confirmação no alto à direita',len(distinct),flush=True)
    done=unique(distinct,'confirmação de '+step)
    check_tick_point(boxes,header,done,candidates,step)
    return done


def caption_done(nodes,caption,*,allow_inline=False):
    """Confirme o texto antes do visto, inclusive com o título Novo reel."""
    visual_guard(nodes)
    check(not feed_visible(nodes) and not cover_find(nodes,CAMERA_ROLL|RECENTS|CROP_LABELS)
          and not next_buttons(nodes),'Legenda | Tela incompatível com a confirmação.')
    inline=bool(find(nodes,REEL_TITLES))
    check(not inline or allow_inline,'Legenda | Confirmação na tela de Novo reel não prevista.')
    # Com o teclado aberto, o Android pode expor o formulário inteiro, inclusive
    # a capa recortada no topo e o rodapé atrás do teclado. A edição só aceita
    # esse contexto após a digitação no fluxo de Novo reel.
    form=publish_screen(nodes) or bool(cover_find(nodes,EDIT_COVER|SHARE_LABELS|DRAFT_LABELS))
    check(not form or (inline and allow_inline),'Legenda | Formulário fora da edição de Novo reel.')
    field=unique(caption_fields(nodes,caption),'legenda digitada')
    if form and not caption_matches(field,caption):
        seen=field.get('text') or field.get('content-desc','')
        print('Legenda | texto divergente | caracteres esperados',len(caption),
              '| lidos',len(seen),'| foco',int(field.get('focused')=='true'),flush=True)
    check(caption_matches(field,caption) and (editable(field) or caption_mark(field)
          or (inline and field.get('focused')=='true')) and not OTHER_INPUT.search(player_id(field)),
          'Legenda | Texto divergente ou campo inesperado. Não vou digitar de novo.')
    check(not any(n is not field and n.get('focused')=='true' and editable(n) for n in nodes),
          'Legenda | Outro campo com foco.')
    if form:
        share,draft=reel_footer(nodes,editing_caption=True)
        check(bounds(field) and editable(field) and (caption_mark(field) or field.get('focused')=='true')
              and not COVER_DANGEROUS.search(action_id(field)),
              'Legenda | Texto fora do campo de edição de Novo reel.')
    done=top_confirmation(nodes,REEL_TITLES if inline else CAPTION_TITLES,'Legenda')
    if form:
        check((cover_words(done)&DONE_LABELS or player_id(done) in DONE_IDS)
              and center(done)[1]<bounds(field)[1]
              and bounds(field)[3]<=min(bounds(share)[1],bounds(draft)[1]),
              'Legenda | Visto, campo e rodapé sem separação segura.')
        print('Legenda | texto completo conferido no campo de Novo reel com rodapé visível.',flush=True)
    return done


def editor_next(nodes):
    """Resolva a duplicação no Android. Nunca escolha pela ordem dos nós do XML."""
    raw=next_buttons(nodes)
    if not raw: return []
    boxes=visible_boxes(nodes)
    if not boxes: return []
    w,h=max(r for _,(_,_,r,_) in boxes),max(b for _,(_,_,_,b) in boxes)
    if w<160 or h<=w: return []
    choices=[]
    for n in raw:
        box=bounds(n)
        if not box: continue
        l,t,r,b=box
        x,y=center(n)
        if x<w*.60 or y<h*.72 or r-l>w*.48 or b-t>h*.16: continue
        choices.append(n)
    if len(raw)>1:
        edits=find(nodes,['editar vídeo','editar video','edit video'])
        if len(choices)<len(raw):
            # Dois alvos distantes só são distinguíveis pela linha de ações do print.
            left=[bounds(n) for n in edits if bounds(n) and bounds(n)[2]<w*.55]
            choices=[n for n in choices if any(t<=center(n)[1]<b for l,t,r,b in left)]
        print('Avançar | elementos',len(raw),'| no rodapé',len(choices),
              '| controles distintos',len(same_control(choices)),flush=True)
    choices=same_control(choices)
    if len(choices)!=1: return []
    x,y=center(choices[0])
    for n,(l,t,r,b) in boxes:
        if not (l<=x<r and t<=y<b): continue
        words=[s for s in label(n) if s]
        if n.get('enabled')=='false' and (n in raw or words or n.get('clickable')=='true'): return []
        if re.search(r'(?:share|publish|discard|delete|draft|send)_button$',player_id(n),re.I): return []
        if words and (n in raw or n.get('clickable')=='true' or b-t<=.16*h):
            if not all(re.fullmatch(r'(?:avançar|next)(?:\s*[→➜➔>])?(?:, (?:botão|button))?|[→➜➔>]',s)
                       for s in words): return []
    return choices


SHARE_LABELS={'compartilhar','share','compartilhar reel','share reel'}
DRAFT_LABELS={'salvar rascunho','save draft'}


def reel_header_action(nodes):
    """O rodapé pode continuar visível enquanto o visto do texto ainda está ativo."""
    title=unique(same_control(cover_find(nodes,REEL_TITLES)),'título de Novo reel')
    cy=center(title)[1]
    boxes=visible_boxes(nodes)
    w=max(box[2] for _,box in boxes)
    return any(l>=w*.72 and t<=cy<=b and (n.get('clickable')=='true' or
               cover_words(n)&DONE_LABELS or player_id(n) in DONE_IDS)
               for n,(l,t,r,b) in boxes)


def _reel_options(nodes):
    return sum(bool(cover_find(nodes,labels)) for labels in (
        {'marcar pessoas','tag people'}, {'adicionar localização','add location'},
        {'renomear áudio','rename audio'}, {'adicionar rótulo de IA','add AI label'},
        {'público','audience'}, {'hashtags','# hashtags'}))>=2


def reel_footer(nodes,*,cover_confirmed=False,editing_caption=False):
    """Reconheça o formulário. Os rótulos do rodapé não autorizam um toque."""
    visual_guard(nodes)
    # Após o visto do texto, a capa pode ficar acima da parte visível do formulário.
    scrolled=(cover_confirmed or editing_caption) and _reel_options(nodes)
    check(not feed_visible(nodes) and find(nodes,{'novo reel','new reel','novo vídeo do reels','new reels'})
          and (cover_find(nodes,EDIT_COVER) or scrolled)
          and not cover_find(nodes,RECENTS|CAMERA_ROLL|CROP_LABELS) and not next_buttons(nodes),
          'Novo reel não confirmado. Compartilhar bloqueado.')
    boxes=visible_boxes(nodes)
    def landmark(labels,name):
        # Antes de preencher o formulário o próprio Instagram pode desabilitar a ação.
        return unique(same_control([n for n,_ in boxes
                                    if any(cover_word(s) in labels for s in label(n) if s)]),name)
    button=landmark(SHARE_LABELS,'Compartilhar em Novo reel')
    draft=landmark(DRAFT_LABELS,'Salvar rascunho em Novo reel')
    lx,ly=center(draft)
    x,y=center(button)
    w,h=max(r for _,(_,_,r,_) in boxes),max(b for _,(_,_,_,b) in boxes)
    if cover_confirmed:
        check(not reel_header_action(nodes),
              'Legenda | Ação ainda visível no alto à direita. Compartilhar bloqueado.')
    check(w>=160 and h>w and lx<w*.48 and x>w*.53 and y>=h*.65 and abs(y-ly)<=h*.035
          and bounds(draft)[2]<=bounds(button)[0],
          'Posições de Compartilhar e Salvar rascunho divergentes.')
    return button,draft


def paired_footer(row,button,draft):
    """Só reconheça a linha clicável se os dois botões tiverem ações próprias."""
    if (row.get('clickable')!='true' or row.get('enabled')!='true' or cover_words(row)
            or row.get('class') not in PLAYER_LAYOUTS|{'androidx.constraintlayout.widget.ConstraintLayout'}
            or not contains_control(row,button) or not contains_control(row,draft)
            or re.search(r'discard|delete|cancel|remove|close|send|back_button|(?:button|btn)$',action_id(row))):
        return False
    # O texto menor pode ter sido escolhido por same_control. Ele precisa estar
    # dentro do botão clicável correspondente, e não apenas na mesma posição.
    active=[n for n,_ in visible_boxes(row.iter('node')) if n is not row and n.get('clickable')=='true']
    if len(active)!=2: return False
    left,right=sorted(active,key=lambda n:bounds(n)[0])
    for n in (row,left,right):
        if (n.get('enabled')!='true' or editable(n) or any(n.get(a)=='true'
                for a in ('checkable','long-clickable','scrollable'))):
            return False
    for control,leaf,labels in ((left,draft,DRAFT_LABELS),(right,button,SHARE_LABELS)):
        if (not contains_control(row,control) or not contains_control(control,leaf) or leaf.get('clickable')=='true'
                or not cover_words(control) or cover_words(control)-labels or cover_words(leaf)-labels
                or same_control([control,leaf])!=[leaf]):
            return False
    if re.search(r'discard|delete|cancel|remove|close|send|share|publish|post_button',action_id(left)):
        return False
    _,t,r,b=bounds(left)
    x,y,_,v=bounds(right)
    # Dois botões separados, alinhados e contidos na mesma faixa do rodapé.
    return r<=x and t<=center(button)[1]<b and y<=center(draft)[1]<v and (
        bounds(row)[3]-bounds(row)[1]<=3*max(v-y,b-t))


def _branch(nodes,leaf):
    parents={child:n for n in nodes for child in n if child.tag=='node'}
    chain=[leaf]
    while chain[-1] in parents:
        chain.append(parents[chain[-1]])
    return chain


def _is_list(n):
    return n.get('scrollable')=='true' or n.get('class') in {
        'android.widget.ScrollView','android.widget.ListView',
        'androidx.recyclerview.widget.RecyclerView','androidx.core.widget.NestedScrollView'}


def _footer_controls(nodes,left,right):
    """Confirme cada ação pelo rótulo interno e seu botão. O pai comum pode ser passivo."""
    def role(n):
        key=action_id(n)
        # Em algumas telas o prefixo do ID nomeia o fluxo, não a ação.
        key=re.sub(r'^(?:clips|reel)_share_(?=(?:save_|draft))','',key)
        if re.search(r'discard|delete|cancel|remove|close|send|back_button|dismiss|confirm|'
                     r'buy|purchase|allow|permission|toggle|share_to|direct_message|story|archive|report',key):
            return 'incompatível'
        save=bool(re.search(r'(?:^|_)(?:draft|drafts|save)(?:_|$)',key))
        share=bool(re.search(r'(?:^|_)(?:share|publish|post)(?:_|$)',key))
        if save and share: return 'ambos'
        if save: return 'rascunho'
        if share: return 'compartilhar'
        return 'neutro'

    def usable(n):
        return (n.get('enabled')=='true' and not editable(n) and not _is_list(n)
                and not any(n.get(k)=='true' for k in ('checkable','long-clickable','password'))
                and n.get('visible-to-user')!='false' and role(n)!='incompatível')

    def control(path,labels,expected):
        leaf=path[0]
        if os.getenv('MODO')=='previa':
            active=[n for n in path if n.get('clickable')=='true']
            print('Rodapé |',expected,'| clicáveis no caminho',len(active),'|',', '.join(
                f'{role(n)} {bounds(n)} rótulo={int(bool(cover_words(n)))} ativo={int(usable(n))}'
                for n in active[:3]),flush=True)
        matches=[n for n,_ in visible_boxes(nodes) if cover_words(n)&labels]
        targets=[n for n in matches if n.get('clickable')=='true']
        # Um rótulo em outra parte da árvore nunca comprova o destino.
        check(len(targets)==1 and len(matches)==2 and leaf in matches and
              leaf.get('clickable')!='true','rótulo ou botão ambíguo em '+expected)
        owner=targets[0]
        check(owner in path and contains_control(owner,leaf) and same_control([owner,leaf])==[leaf],
              'rótulo fora do botão em '+expected)
        for n in (owner,leaf):
            check(usable(n) and not cover_words(n)-labels and role(n) in ('neutro',expected),
                  'ação divergente ou desativada em '+expected)
        check(not any(n is not owner and n.get('clickable')=='true'
                      for n,_ in visible_boxes(owner.iter('node'))),'outra ação dentro de '+expected)
        return owner

    a=control(left,DRAFT_LABELS,'rascunho')
    b=control(right,SHARE_LABELS,'compartilhar')
    check(bounds(a)[2]<bounds(b)[0],'áreas dos botões misturadas')
    verified={a,b}
    # Cada botão pode ter um pai clicável próprio ou ambos podem dividir a barra.
    # São aceitos somente ancestrais XML com geometria, identidade e ações coerentes.
    for path,owner,other,expected in ((left,a,b,'rascunho'),(right,b,a,'compartilhar')):
        wrappers=[n for n in path[1:] if n is not owner and n.get('clickable')=='true']
        check(len(wrappers)<=1,'várias ações acima do botão de '+expected)
        for n in wrappers:
            if n in verified: continue
            both=n in left and n in right
            kind=role(n)
            box=bounds(n)
            check(usable(n) and not cover_words(n) and contains_control(n,owner)
                  and (n.get('class','').endswith(('Layout','ViewGroup','View','Button'))
                       or n.get('class') in PLAYER_LAYOUTS),
                  'agrupador inválido em '+expected)
            height=bounds(owner)[3]-bounds(owner)[1]
            check(box[3]-box[1]<=3*height,'agrupador alto demais em '+expected)
            if both:
                check(contains_control(n,other) and (kind=='ambos' or paired_footer(n,right[0],left[0])
                      or (kind=='compartilhar' and re.search(r'footer|container|button_bar',action_id(n)))),
                      'ação da barra comum não reconhecida')
                children={a,b}
            else:
                separate=box[2]<=bounds(other)[0] if owner is a else box[0]>=bounds(other)[2]
                check(separate and kind==expected,'agrupador não corresponde a '+expected)
                children={owner}
            active={item for item,_ in visible_boxes(n.iter('node')) if item is not n and item.get('clickable')=='true'}
            check(active==children,'ação extra dentro do agrupador')
            verified.add(n)
    return a,b,verified


def _settings_row(nodes,row,button,draft):
    """Só investigue uma linha da lista de opções que cruza os DOIS botões fixos."""
    def reject(reason):
        print('Conflito | verificação do rodapé |',reason,flush=True)
        return None
    left,right=_branch(nodes,draft),_branch(nodes,button)
    branch=_branch(nodes,row)
    if (left[-1] is not right[-1] or left[-1] is not branch[-1] or row in left+right
            or any(_is_list(n) for n in left+right)
            or row.get('class') not in PLAYER_LAYOUTS or row.get('clickable')!='true'
            or cover_words(row) or COVER_DANGEROUS.search(action_id(row))
            or re.search(r'draft|discard|delete|cancel|remove|close|send|back_button',player_id(row),re.I)):
        return reject('estrutura diferente de uma linha separada')
    # Uma lista flutuante, mesmo com as mesmas dimensões, não basta.
    if not any(_is_list(n) and n not in left+right and _reel_options(list(n.iter('node'))) for n in branch[1:]):
        return reject('lista de opções do Reel não confirmada')
    contents=visible_boxes(row.iter('node'))
    labels=sum(bool(cover_words(n)) for n,_ in contents)
    switches=[n for n,_ in contents if n.get('checkable')=='true']
    special=labels==2 and (not switches or (len(switches)==1 and switches[0] is not row))
    switch=None
    if special and switches:
        switch=switches[0]
        if not contains_control(row,switch):
            return reject('seletor fora da linha')
        # O seletor não pode ocupar o ponto escolhido mesmo com a cor correta.
        u,v,q,z=bounds(switch)
        if any(u<=cx<q and v<=cy<z for cx,cy in (center(button),center(draft))):
            return reject('seletor no ponto de toque')
    elif not special and (labels!=1 or switches):
        return reject('rótulos ou seletores ambíguos')
    for n,_ in contents:
        toggle=special and n is switch
        if (n.get('enabled')!='true' or editable(n) or _is_list(n)
                or any(n.get(a)=='true' for a in ('long-clickable','password'))
                or (not toggle and n is not row and n.get('clickable')=='true')
                or (n.get('class','').endswith('Button') and not toggle)
                or COVER_DANGEROUS.search(action_id(n))
                or any(COVER_DANGEROUS.search(word) for word in cover_words(n))):
            return reject('linha com controle ou ação incompatível')
    if special and not all(contains_control(row,n) for n,_ in contents if n is not row):
        return reject('limites da opção não confirmados')
    try:
        a,b,verified=_footer_controls(nodes,left,right)
    except RuntimeError as exc:
        return reject(str(exc))
    w=max(box[2] for _,box in visible_boxes(nodes))
    x1,y1,x2,y2=bounds(row)
    dl,dt,dr,db=bounds(a)
    sl,st,sr,sb=bounds(b)
    height=sb-st
    if not (240<=w<=4096 and x1<=dl<dr<sl<sr<=x2 and y1<=center(draft)[1]<y2
            and .65*height<=y2-y1<=1.6*height and .055*w<=height<=.18*w
            and max(abs(st-dt),abs(sb-db))<=.1*height and min(dr-dl,sr-sl)>.33*w
            and max(sr-sl,dr-dl)<=.52*w and max(sb,db)<=4096):
        return reject('posições da linha e dos botões divergentes')
    # Um controle estranho ao par que intercepte qualquer um dos dois centros
    # impede a conferência por cores, inclusive se estiver fora da barra no XML.
    for n,(l,t,r,bottom) in visible_boxes(nodes):
        if n is row or n in verified: continue
        if n.get('clickable')=='true' or n.get('long-clickable')=='true' or n.get('checkable')=='true':
            if any(l<=x<r and t<=y<bottom for x,y in (center(draft),center(button))):
                return reject('outro controle sobre o par de botões')
    return (w,(bounds(a),bounds(draft)),(bounds(b),bounds(button))),verified|({n for n,_ in contents} if special else {row}),special


def _footer_samples(width,left,right):
    """Amostre o fundo e o texto de cada botão nas posições da leitura atual."""
    offsets=[]
    for (l,t,r,b),(u,v,s,z) in (left,right):
        # Oito posições de fundo e 32 no interior da caixa de texto.
        for x,y in ((.13,.5),(.87,.5),(.23,.16),(.5,.16),(.77,.16),(.23,.84),(.5,.84),(.77,.84)):
            offsets.append((t+int(y*(b-t)))*width+l+int(x*(r-l)))
        for y in (.43,.57):
            for k in range(16):
                offsets.append((v+int(y*(z-v)))*width+u+(2*k+1)*(s-u)//32)
    return offsets


# Leitor Android incluído neste arquivo para dispensar alterações
# no Dockerfile. Rodape.java e Camadas.java são compilados em classes.dex.
# A leitura de camadas só é feita se takeScreenshot devolver false e se o XML
# identificar uma barra comum. O leitor não executa ações ou envia imagens.
_FOOTER_SHA256='8524b7ad3cf6023bb94259d888f9a447a54937587dbc358b02aec1c40c1d69dd'
_FOOTER_JAR=(
    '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'
    'AAEAAQA5AAAAkhIAAAAA'
)


def _native_footer_command(tag,width,positions,boxes=None):
    """Um processo de leitura, limitado no próprio Android antes do prazo HTTP."""
    check(re.fullmatch(r'mpcolors_[a-f0-9]{20}',tag) and type(width) is int and 240<=width<=4096
          and 0<len(positions)<=80 and all(type(i) is int and 0<=i<4096*width for i in positions)
          and list(positions)==sorted(set(positions)),'Parâmetros do rodapé inválidos.')
    points=','.join(str(pos-last) for pos,last in zip(positions,[-1]+list(positions[:-1])))
    extra=''
    if boxes is not None:
        check(len(boxes)==6 and all(len(box)==4 and all(type(i) is int for i in box)
              and 0<=box[0]<box[2]<=width and 0<=box[1]<box[3]<=4096 for box in boxes),
              'Limites inválidos na conferência da barra.')
        extra=' -e boxes '+','.join(str(i) for box in boxes for i in box)
    return (
        f'umask 077; cd /data/local/tmp/{tag} || {{ echo MPPATH; exit 0; }}; '
        f'ig() ( {visao.FOCUS} ); fail() {{ echo "$1"; exit 0; }}; '
        'trap \'rm -f rodape.png\' EXIT; chmod 400 rodape.jar || fail MPJAR; '
        'h=$(sha256sum < rodape.jar 2>/dev/null) || fail MPJAR; '
        f'[ "${{h%% *}}" = "{_FOOTER_SHA256}" ] || fail MPJAR; '
        'command -v uiautomator >/dev/null || fail MPNATIVE; '
        'limit=""; if test -x /system/bin/timeout; then limit="/system/bin/timeout -s KILL 15"; fi; '
        'ig || fail MPFOCUS; '
        'msg=$($limit uiautomator runtest "$PWD/rodape.jar" -c br.piloto.Rodape#testCores '
        f'-e outputFormat simple -e tag {tag} -e width {width} -e pixels {points}{extra} 2>&1); rc=$?; '
        'ig || fail MPFOCUS; '
        'case "$msg" in *SecurityException*|*"Permission denied"*) fail MPDENIED;; '
        '*ClassNotFoundException*|*NoClassDefFoundError*) fail MPNATIVE;; esac; '
        'case "$rc" in 0) ;; 124|137|143) fail MPTIME;; *) fail MPRUN;; esac; '
        'printf "%s\\n" "$msg" | grep -E "^(MP[A-Z]+|MPF7:[a-f0-9]+:END|MPZ9:[0-9]+:[0-9]+:END)[[:space:]]*$" || echo MPOUTPUT'
    )


def _native_footer(shell,width,ordered,boxes=None):
    """Só saem do Android as amostras, a ordem de duas camadas ou um código de falha."""
    import hashlib
    from colar import _send
    jar=base64.b64decode(_FOOTER_JAR,validate=True)
    if hashlib.sha256(jar).hexdigest()!=_FOOTER_SHA256: return 'MPJAR'
    tag='mpcolors_'+secrets.token_hex(10)
    folder='/data/local/tmp/'+tag
    print('Rodapé | leitura nativa 09 | preparando auxiliar no Android.',flush=True)
    cmd=_native_footer_command(tag,width,ordered,boxes)
    if shell(f'umask 077; mkdir {folder} && echo MPDIR')!='MPDIR':
        return 'MPPATH'
    stage='transferência do leitor'
    try:
        _send(shell,folder+'/rodape.jar',jar)
        stage='UI Automator'
        print('Rodapé | UI Automator | conferindo as cores'+
              (' ou a ordem das camadas' if boxes else '')+' sem tocar.',flush=True)
        reply=shell(cmd)
    except (ValueError,TypeError,OSError,RuntimeError):
        print('Rodapé | interrupção na etapa',stage,flush=True)
        raise
    finally:
        try:
            removed=shell(f'rm -f {folder}/rodape.png {folder}/rodape.jar && '
                          f'rmdir {folder} 2>/dev/null; test ! -e {folder} && echo MPCLEANOK')
        except (ValueError,TypeError,OSError,RuntimeError):
            removed=None
        if removed!='MPCLEANOK':
            print('Rodapé | remoção dos arquivos temporários não confirmada.',flush=True)
    return reply if removed=='MPCLEANOK' else 'MPCLEAN'


def _footer_command(width,offsets):
    """Leia os pontos de uma mesma linha juntos. Só as cores escolhidas saem do Android."""
    path='/data/local/tmp/mp_footer_'+secrets.token_hex(10)
    # No aparelho, abrir o arquivo e pular milhões de blocos de 4 bytes por
    # pixel pode exceder o tempo do exeCommand. od -j recebe o salto em bytes.
    rows={}
    for pos in sorted(set(offsets)):
        y,x=divmod(pos,width)
        rows.setdefault(y,[]).append(x)
    # Linhas de texto e bordas costumam repetir as mesmas colunas. Defina
    # cada seletor uma vez para manter o pedido curto no PhoneGrid.
    selectors={}
    parts=[]
    for y,xs in rows.items():
        cols=tuple(xs)
        if cols not in selectors:
            name='pick'+str(len(selectors))
            selectors[cols]=name
            fields=''.join('${'+str(x+1)+'}' for x in xs)
            parts.append(f'{name}() {{ [ $# = {width} ] || fail MPSAMPLE; v=$v{fields}; }}; ')
        parts.append(f'{selectors[cols]} $(line {4*y*width}); ')
    # Cada palavra de 32 bits tem oito algarismos hexadecimais. Sem -v, od
    # encurta repetições e desloca todas as colunas que vêm depois delas.
    return (
        f'umask 077; set -f; p={path}; trap \'rm -f "$p"\' EXIT; ig() ( {visao.FOCUS} ); '
        'fail() { echo "$1"; exit 0; }; ig || fail MPFOCUS; '
        'limit=""; if test -x /system/bin/timeout; then limit="/system/bin/timeout -s KILL 10"; fi; '
        '$limit screencap > "$p" 2>/dev/null || fail MPCAP; '
        'set -- $(od -An -tu4 -N12 "$p" 2>/dev/null); '
        f'[ $# = 3 ] && [ "$1" = {width} ] && [ "$2" -gt "$1" ] && [ "$2" -le 4096 ] && '
        f'[ "$2" -gt {max(rows)} ] && '
        '{ [ "$3" = 1 ] || [ "$3" = 2 ]; } || fail MPFORMAT; '
        'n=$(wc -c < "$p"); h=$((n-4*$1*$2)); '
        '[ "$h" = 16 ] || [ "$h" = 12 ] || fail MPSIZE; '
        f'line() {{ od -An -v -tx4 -j $((h+$1)) -N{width*4} "$p" 2>/dev/null; }}; v=; '
        +''.join(parts)+
        'rm -f "$p" && [ ! -e "$p" ] || fail MPCLEAN; '
        'ig && echo "MPF7:$v:END" || echo MPFOCUS'
    )


def _footer_error(exc):
    """Nunca repasse a mensagem da API, que pode incluir a chamada ou dados privados."""
    if isinstance(exc, TimeoutError) or isinstance(getattr(exc,'reason',None),TimeoutError):
        return 'tempo esgotado ao ler as cores no PhoneGrid'
    if isinstance(exc, RuntimeError):
        code=re.match(r'PhoneGrid exeCommand código (-?[0-9]{1,8})\b',str(exc))
        return 'PhoneGrid recusou a leitura do rodapé'+(' | código '+code[1] if code else '')
    if isinstance(exc, OSError):
        return 'falha de conexão ao ler o rodapé no PhoneGrid'
    return 'resposta ilegível do PhoneGrid na leitura do rodapé'


def _check_footer_colors(shell,geometry,*,layers=None):
    width,left,right=geometry
    boxes=(*left,*right,*layers) if layers is not None else None
    offsets=_footer_samples(width,left,right)
    ordered=sorted(set(offsets))
    start=time.monotonic()
    try:
        reply=_native_footer(shell,width,ordered,boxes)
        # Uma única alternativa local quando o leitor não conseguiu capturar.
        # Nunca repetir após recusa, timeout, foco perdido ou cores inválidas.
        if reply in ('MPNATIVE','MPNOCAP'):
            boxes=None
            print('Rodapé |',reply,'| conferindo cores via screencap local.',flush=True)
            reply=shell(_footer_command(width,offsets))
    except (ValueError,TypeError,OSError,RuntimeError) as exc:
        return _footer_error(exc)+f' | {time.monotonic()-start:.1f} s'
    if not isinstance(reply,str): return 'resposta ausente na leitura do rodapé'
    if boxes is not None and reply.startswith('MPZ'):
        return _check_layer_result(reply)
    errors={'MPPATH':'pasta temporária indisponível','MPJAR':'integridade do leitor não confirmada',
            'MPFOCUS':'Instagram perdeu o foco','MPTIME':'leitor nativo interrompido ou prazo de 15 s esgotado',
            'MPRUN':'executor do Android interrompido','MPNOCAP':'captura nativa não disponível',
            'MPDECODE':'imagem nativa ilegível','MPDENIED':'Android recusou a leitura',
            'MPREAD':'erro de leitura do UI Automator','MPOUTPUT':'sem resposta do leitor',
            'MPCLEAN':'limpeza da captura não confirmada'}
    if reply in errors: return errors[reply]+' | '+reply
    if reply in ('MPCAP','MPFORMAT','MPSIZE','MPSAMPLE'):
        return 'falha na leitura local do rodapé '+reply
    match=re.fullmatch(r'MPF7:([0-9a-fA-F]+):END',reply.strip())
    if not match: return 'resposta inválida na leitura do rodapé'
    if len(match[1])!=8*len(ordered): return 'leitura incompleta do rodapé'
    # od -tx4 representa RGBA em ordem nativa (Android little-endian).
    data=bytes.fromhex(match[1])
    # A resposta é A,B,G,R por ponto. Reponha R,G,B e a ordem solicitada.
    samples={pos:data[i+1:i+4][::-1] for pos,i in zip(ordered,range(0,len(data),4))}
    colors=[samples[pos] for pos in offsets]
    grey,text_left,blue,text_right=colors[:8],colors[8:40],colors[40:48],colors[48:]
    if not all(b>=175 and b-max(r,g)>=60 and max(r,g)<160 for r,g,b in blue):
        return 'fundo azul de Compartilhar não confirmado'
    if not all(185<=min(p)<=248 and max(p)-min(p)<=25 for p in grey):
        return 'fundo cinza de Salvar rascunho não confirmado'
    if any(any(max(c)-min(c)>18 for c in zip(*patch)) for patch in (grey,blue)):
        return 'cores irregulares no rodapé'
    if sum(max(p)<145 for p in text_left)<3 or sum(min(p)>195 for p in text_right)<3:
        return 'contraste dos dois rótulos não confirmado'
    print('Rodapé | botões confirmados por estrutura e cor. Linha da lista identificada.',flush=True)
    return None


def _check_layer_result(reply):
    """Sem imagem, exija confirmação nativa dos controles e duas ordens distintas."""
    messages={'MPZROOT':'janela ativa não encontrada','MPZTREE':'leitura incompleta da tela',
              'MPZBLOCK':'controle incompatível na barra','MPZEXTRA':'outra ação sobre os botões',
              'MPZDUP':'controle repetido','MPZACTION':'botão sem ação de clique',
              'MPZBAR':'barra mudou de posição','MPZBUTTON':'posição dos botões mudou',
              'MPZROW':'linha da lista mudou','MPZLABEL':'rótulos não confirmados',
              'MPZLIST':'lista não confirmada','MPZPATH':'estrutura da tela mudou',
              'MPZUNKNOWN':'Android não distinguiu as camadas','MPZABOVE':'lista à frente da barra',
              'MPZAPI':'Android sem leitura de camadas','MPZREAD':'falha ao consultar as camadas',
              'MPZSAMPLE':'posições incompletas'}
    if reply in messages: return 'sem captura | '+messages[reply]+' | '+reply
    pair=re.fullmatch(r'MPZ9:([1-9][0-9]{0,5}):([1-9][0-9]{0,5}):END',reply)
    if not pair or int(pair[1])>=int(pair[2]): return 'ordem das camadas não confirmada'
    print('Rodapé | sem captura | botões ativos e barra à frente da lista confirmados pelo Android.'
          ' | lista',pair[1],'| barra',pair[2],flush=True)
    return None


def preview_conflict(nodes,obstacle,button,draft):
    """Resuma o nó que bloqueou a prévia, sem texto livre, XML, IDs ou novos gestos."""
    try:
        # A ordem dos nós na leitura não determina qual camada recebe o toque.
        branch=_branch(nodes,obstacle)
        target=_branch(nodes,button)
        common=next((n for n in branch if n in target),None)
        relation=('ancestral' if obstacle in target else 'descendente' if button in branch
                  else 'ramo separado' if common is not None else 'sem ancestral comum visível')
        def family(n):
            if _is_list(n): return 'lista'
            if n.get('class') in PLAYER_LAYOUTS: return 'layout'
            if n.get('class','').endswith('Button'): return 'botão'
            return 'outro'
        left,top,right,bottom=bounds(obstacle)
        dx,dy=center(draft)
        both=left<=dx<right and top<=dy<bottom
        subtree=visible_boxes(obstacle.iter('node'))
        print('Conflito | elemento',family(obstacle),bounds(obstacle),'|',relation,
              '| centros', 'ambos' if both else 'só Compartilhar',
              '| clicável',int(obstacle.get('clickable')=='true'),
              '| toque longo',int(obstacle.get('long-clickable')=='true'),flush=True)
        print('Conflito | lista separada do botão',int(any(_is_list(n) for n in branch if n not in target)),
              '| lista comum',int(any(_is_list(n) for n in branch if n in target)),
              '| contém seletor',int(any(n.get('checkable')=='true' for n,_ in subtree)),
              '| filhos com rótulo',sum(bool(cover_words(n)) for n,_ in subtree if n is not obstacle),
              '| id de ação',int(bool(COVER_DANGEROUS.search(action_id(obstacle)))),flush=True)
    except Exception:
        # Um diagnóstico incompleto nunca suspende o bloqueio.
        print('Conflito | detalhes indisponíveis',flush=True)


def share_obstacle(nodes,button,draft,*,shell=None,visual_switch=True):
    # Só passar caixas quando o XML identificar a barra e a lista separadamente.
    """Diagnóstico local, também usado como bloqueio obrigatório antes de publicar."""
    if button.get('enabled')!='true' or draft.get('enabled')!='true':
        return 'botão desativado'
    x,y=center(button)
    grouped=False
    geometry=None
    special=False
    layers=None
    verified=set()
    boxes=visible_boxes(nodes)
    if shell is not None:
        # Observe a lista antes de avaliar os pais dos botões, em qualquer ordem de leitura.
        dx,dy=center(draft)
        rows=[n for n,(l,t,r,b) in boxes if l<=dx<x<r and t<=y<b and t<=dy<b
              and n.get('clickable')=='true' and n.get('enabled')=='true'
              and not contains_control(n,button) and not contains_control(n,draft)]
        if len(rows)==1:
            result=_settings_row(nodes,rows[0],button,draft)
            if result is not None:
                geometry,verified,special=result
                common=[n for n in verified if contains_control(n,button) and contains_control(n,draft)]
                if len(common)==1:
                    bar=common[0]
                    # Não usar a ordem do XML como ordem visual. O leitor Android
                    # revalida os alvos e compara a ordem de desenho dos dois ramos.
                    if not special or (paired_footer(bar,button,draft)
                            and all(contains_control(bar,n) for n in verified
                                    if n is not bar and n.get('clickable')=='true'
                                    and (contains_control(n,button) or contains_control(n,draft)))):
                        layers=(bounds(bar),bounds(rows[0]))
    for n,(l,t,r,b) in boxes:
        if not (l<=x<r and t<=y<b) or n in verified: continue
        if n.get('enabled')!='true': return 'elemento desativado'
        if passive_layout(n,button,draft) or paired_footer(n,button,draft):
            grouped=grouped or contains_control(n,draft)
            continue
        words=cover_words(n)
        if words-SHARE_LABELS: return 'outro rótulo no ponto de toque'
        if (editable(n) or n.get('checkable')=='true' or
                re.search(r'draft|discard|delete|cancel|remove|close|send|back_button',player_id(n),re.I)):
            return 'ação incompatível'
        if n is not button and (n.get('clickable')=='true' or n.get('long-clickable')=='true'
                                or n.get('class','').endswith('Button')):
            # O texto pode estar dentro do botão. Um irmão sobreposto não é seu pai.
            if not (contains_control(n,button) and not contains_control(n,draft)
                    and (words or re.search(r'(?:^|_)(?:share|publish|post)(?:_button)?$',player_id(n),re.I))):
                preview_conflict(nodes,n,button,draft)
                return 'outro controle clicável'
    if geometry is not None:
        print('Rodapé | Rascunho e Compartilhar identificados separadamente.',flush=True)
        if (special and layers and os.getenv('MODO') in PLAYER_MODES
                and os.getenv('RODAPE_DIRETO','SIM')=='SIM'):
            # O par foi validado por _footer_controls e paired_footer. A única
            # interseção tolerada é a linha da lista identificada em _settings_row.
            # Nunca ignorar um segundo controle, diálogo ou seletor no ponto.
            owners=[n for n in verified if bounds(n)==geometry[2][0]
                    and contains_control(n,button) and n.get('clickable')=='true'
                    and n.get('enabled')=='true' and n.get('visible-to-user')!='false'
                    and n.get('package')==APP and cover_words(n)&SHARE_LABELS]
            if len(owners)==1 and button.get('package')==APP and draft.get('package')==APP:
                print('Rodapé | Compartilhar identificado no Android | botão',
                      bounds(owners[0]),'| ponto interno',(x,y),flush=True)
                return None
        if special and not visual_switch:
            return 'outro controle clicável'
        if special:
            print('Rodapé | linha com dois rótulos |',
                  'cores ou ordem das camadas' if layers else 'barra comum não confirmada, somente cores',flush=True)
        failure=_check_footer_colors(shell,geometry,layers=layers)
        if special and failure:
            print('Rodapé | sem confirmação visual |',failure,flush=True)
            if any(tag in failure for tag in ('MPFOCUS','MPCLEAN','MPDENIED','MPTIME')):
                return failure
            # Sem cor confirmada, só tentar reposicionar a lista. Nada de ponto alternativo.
            return 'conferência visual pendente'
        return failure
    if grouped: print('Rodapé | agrupador comum de Salvar rascunho e Compartilhar identificado.',flush=True)
    return None


def completed_reel(nodes,caption,*,cover_confirmed=False):
    """Confira o texto inteiro no formulário certo, sem resolver um gesto."""
    footer=reel_footer(nodes,cover_confirmed=cover_confirmed)
    checked_caption(nodes,caption)
    return footer


def share_target(nodes,caption,*,cover_confirmed=False,shell=None):
    """Somente na publicação, exija também que o ponto do gesto seja seguro."""
    button,draft=completed_reel(nodes,caption,cover_confirmed=cover_confirmed)
    reason=share_obstacle(nodes,button,draft,shell=shell if cover_confirmed else None)
    if reason: raise RuntimeError('Compartilhar bloqueado. '+reason.capitalize()+'.')
    return center(button)


def _free_share_point(nodes,button,draft):
    """Só considere áreas internas de um botão confirmado pela árvore do Android."""
    try:
        left,right=_branch(nodes,draft),_branch(nodes,button)
        _,owner,verified=_footer_controls(nodes,left,right)
    except RuntimeError as exc:
        print('Conflito | botão não confirmado |',str(exc),flush=True)
        return None
    l,t,r,b=bounds(owner)
    w,h=r-l,b-t
    if h<32 or w<h or w>6*h or left[-1] is not right[-1]:
        return None
    margin=max(5,h//8)
    blocked=[]
    for n,box in visible_boxes(nodes):
        if n is button or n in verified or passive_layout(n,button,draft):
            continue
        x1,y1,x2,y2=box
        if x2<=l or x1>=r or y2<=t or y1>=b: continue
        if (editable(n) or n.get('checkable')=='true' or n.get('long-clickable')=='true'
                or n.get('class','').endswith('Button') or cover_words(n)
                or n.get('enabled')!='true' or COVER_DANGEROUS.search(action_id(n))
                or re.search(r'draft|discard|delete|cancel|remove|close|send|back_button',player_id(n),re.I)):
            return None
        if n.get('clickable')=='true':
            if n in right or contains_control(owner,n): return None
            blocked.append(box)
    if not blocked: return None
    # Amostras internas, com folga até a borda e qualquer área concorrente.
    options=[]
    for i in range(2,15):
        for j in range(2,7):
            x,y=l+w*i//16,t+h*j//8
            gap=min(x-l,r-1-x,y-t,b-1-y)
            for a,c,d,e in blocked:
                gap=min(gap,max(a-x,x-d+1,c-y,y-e+1))
            if gap>=margin:
                options.append((gap,-abs(x-(l+r)//2),-abs(y-(t+b)//2),x,y))
    if not options: return None
    return max(options)[-2:],bounds(owner),bounds(button),bounds(draft),tuple(sorted(blocked))


def _footer_scroll(nodes,button,draft):
    """Reconheça a linha da lista que cobre o par. Nunca tocar na própria linha."""
    left,right=_branch(nodes,draft),_branch(nodes,button)
    boxes=visible_boxes(nodes)
    rows=[]
    for n,(l,t,r,b) in boxes:
        if (n in left or n in right or n.get('clickable')!='true' or
                not all(l<=x<r and t<=y<b for x,y in (center(button),center(draft)))):
            continue
        rows.append(n)
    if len(rows)!=1: return None
    row=rows[0]
    path=_branch(nodes,row)
    if (path[-1] is not left[-1] or path[-1] is not right[-1] or
            row.get('class') not in PLAYER_LAYOUTS or row.get('enabled')!='true'
            or cover_words(row) or COVER_DANGEROUS.search(action_id(row))):
        return None
    contents=visible_boxes(row.iter('node'))
    if (sum(bool(cover_words(n)) for n,_ in contents)!=2 or
            not any(n.get('checkable')=='true' for n,_ in contents)): return None
    lists=[n for n in path[1:] if n not in left+right and _is_list(n)
           and n.get('enabled')=='true' and bounds(n) and _reel_options(list(n.iter('node')))]
    if not lists: return None
    panel=lists[0]
    l,t,r,b=bounds(panel)
    top=min(bounds(button)[1],bounds(draft)[1],bounds(row)[1],b)
    span=top-t
    if span<450 or r-l<240: return None
    # Arraste para baixo, afastado do rodapé, dos seletores e dos campos.
    for pct in (48,54,42,60):
        y=t+span*pct//100
        end=y+span*26//100
        for col in (50,38,62,26):
            x=l+(r-l)*col//100
            pad=max(8,(r-l)//45)
            for n,(x1,y1,x2,y2) in boxes:
                if not (x1-pad<=x<x2+pad and y1-pad<=end and y2+pad>=y): continue
                if n is panel: continue
                if (n.get('checkable')=='true' or editable(n) or n.get('long-clickable')=='true'
                        or n.get('class','').endswith(('Button','Switch','SeekBar','CheckBox'))
                        or COVER_DANGEROUS.search(action_id(n)) or
                        (n.get('clickable')=='true' and (n.get('class') not in PLAYER_LAYOUTS
                         or not contains_control(panel,n) or cover_words(n)))):
                    break
            else:
                return (x,y,end,bounds(row),bounds(button),bounds(draft),bounds(panel))
    return None


def _move_footer_list(app,plan):
    x,y,end=plan[:3]
    app.footer_moved=True
    print('Rodapé | deslocando a lista uma vez antes de conferir os botões.',flush=True)
    check(app.shell(f'{visao.FOCUS} && input swipe {x} {y} {x} {end} 360 && echo MPROLL')=='MPROLL',
          'Rodapé | gesto sem confirmação. Compartilhar bloqueado.')
    time.sleep(1)


def _read_share_point(app,nodes,caption):
    """Até três releituras antes da reserva. Nunca repetir o gesto de envio."""
    previous=plan=None
    inspect_colors=True
    for attempt in range(4):
        button,draft=completed_reel(nodes,caption,cover_confirmed=app.cover_confirmed)
        reason=share_obstacle(nodes,button,draft,shell=app.shell if app.cover_confirmed else None,visual_switch=inspect_colors)
        if not reason: return center(button)
        if reason=='conferência visual pendente':
            inspect_colors=False
            if getattr(app,'footer_moved',False) is True:
                raise RuntimeError('Compartilhar bloqueado. Rodapé sem confirmação visual após rolagem.')
        if reason not in ('outro controle clicável','conferência visual pendente') or not app.cover_confirmed:
            raise RuntimeError('Compartilhar bloqueado. '+reason.capitalize()+'.')
        candidate=_free_share_point(nodes,button,draft) if inspect_colors else None
        if candidate is not None and candidate==previous:
            print('Compartilhar | ponto livre confirmado em duas leituras',candidate[0],flush=True)
            return candidate[0]
        previous=candidate
        move=None
        if candidate is None and attempt<3 and getattr(app,'footer_moved',False) is not True:
            move=_footer_scroll(nodes,button,draft)
            if move is not None and move==plan:
                _move_footer_list(app,move)
                inspect_colors=True
        plan=move
        if attempt<3:
            print('Compartilhar | nova leitura',attempt+1,'/3 |',
                  'conferindo área livre' if candidate else 'sem ponto seguro',flush=True)
            time.sleep(1)
            try:
                nodes=app.screen('releitura do rodapé')
            except Exception as exc:
                raise RuntimeError('Compartilhar bloqueado. Falha na releitura do rodapé: '
                                   +type(exc).__name__) from exc
    raise RuntimeError('Compartilhar bloqueado. Outro controle clicável. Sem ponto seguro estável.')


def blank_reel(nodes,caption):
    """O toque em Editar capa precede o teclado. Não sobrescreva rascunhos."""
    share,draft=reel_footer(nodes)
    field=unique(caption_fields(nodes,caption),'campo vazio da legenda')
    check_empty_caption(field)
    check(bounds(field) and not COVER_DANGEROUS.search(action_id(field)) and field.get('focused')!='true' and
          not any(editable(n) and n.get('focused')=='true' for n in nodes),
          'Legenda | Entrada já ativa ou sem posição em Novo reel.')
    button=checked_edit_cover(nodes,cover_find(nodes,EDIT_COVER))
    _,top,_,bottom=bounds(field)
    footer=min(bounds(share)[1],bounds(draft)[1])
    check(bounds(button)[3]<=top and bottom<=footer,
          'Capa | Campo de legenda fora da área entre capa e rodapé.')
    x,y=center(field)
    for n,(l,t,r,b) in visible_boxes(nodes):
        if n is field or not (l<=x<r and t<=y<b) or passive_layout(n,field): continue
        check(not COVER_DANGEROUS.search(' '.join([action_id(n),*cover_words(n)]))
              and (n.get('clickable')!='true' or caption_mark(n)
                   or (not cover_words(n) and contains_control(n,field))),
              'Legenda | Outro controle sobre o campo. Nenhum toque.')
    return field


def layout_report(step,nodes):
    """Em caso de bloqueio, resuma a leitura já feita. Nunca registre conteúdo livre."""
    if step not in CREATION_READS and step!='conferência final de Novo reel': return
    try:
        visual_guard(nodes)
        boxes=visible_boxes(nodes)
        width=max((b[2] for _,b in boxes),default=0)
        print('Mapa |',step,'| elementos',len(boxes),flush=True)
        choices=[]
        for n,(l,t,r,b) in boxes:
            words=cover_words(n)
            if words&SHARE_LABELS: role='Compartilhar'
            elif words&DRAFT_LABELS: role='Rascunho'
            elif words&EDIT_COVER: role='Capa'
            elif caption_mark(n) or editable(n): role='Legenda'
            elif any(roll_label(s) for s in words): role='Rolo'
            elif words&RECENTS: role='Recentes'
            elif words&DONE_LABELS or player_id(n) in DONE_IDS: role='Visto'
            elif l>=width*.72 and t<width*.45 and n.get('clickable')=='true': role='Alto à direita'
            else: continue
            choices.append((role,n))
        for role,target in choices[:10]:
            x,y=center(target)
            others=[]
            for n,(l,t,r,b) in boxes:
                if n is target or not (l<=x<r and t<=y<b): continue
                if passive_layout(n,target): continue
                kind='pai' if contains_control(n,target) else 'filho' if contains_control(target,n) else 'sobreposto'
                if n.get('enabled')!='true': kind+=' desativado'
                if n.get('clickable')=='true': kind+=' clicável'
                if cover_words(n): kind+=' com rótulo'
                if COVER_DANGEROUS.search(action_id(n)): kind+=' id de ação'
                others.append(kind)
            print('Mapa |',role,bounds(target),'| ativo',int(target.get('enabled')=='true'),
                  '| clicável',int(target.get('clickable')=='true'),'| outros',len(others),
                  ', '.join(others[:5]),flush=True)
    except Exception:
        # Nunca mascare o motivo original, nem imprima a exceção ou o XML.
        print('Mapa | leitura indisponível.',flush=True)


def visual_point(stage,reading,nodes,caption=None,confirm_advance=None):
    """Use apenas um controle da captura XML renovada que coincide com a imagem."""
    visual_guard(nodes)
    check(reading.target==stage and reading.screen==visao.TARGETS[stage][0],
          'Visão | Nenhum alvo seguro para '+stage+'.')
    w,h=reading.size
    x,y=reading.x*w/1000,reading.y*h/1000
    boxes=visible_boxes(nodes)
    check(all(r<=w and b<=h for _,(_,_,r,b) in boxes),'Visão | Dimensões da tela mudaram.')
    if stage!='perfil':
        check(not feed_visible(nodes),'Visão | O Instagram voltou ao feed.')
    if stage not in ('legenda','capa'):
        check(not publish_screen(nodes),'Visão | Controles de publicação visíveis. Toque cancelado.')
    if stage=='avancar':
        check(not find(nodes,EDIT_COVER) and not any(n.get('class')=='android.widget.EditText' for n in nodes),
              'Visão | Campo ou capa já visível. Avançar bloqueado.')
    if stage in ('legenda','capa'):
        check(find(nodes,REEL_TITLES) or (publish_screen(nodes) and find(nodes,EDIT_COVER)),
              'Visão | Novo reel não confirmado.')
        if stage=='capa': checked_caption(nodes,caption)
    if stage in ('rolo','concluir'):
        check(find(nodes,EDIT_COVER|CAMERA_ROLL|{'cortar imagem do perfil','crop profile picture'}),
              'Visão | Editor da capa não confirmado.')
    if stage=='primeira':
        check(find(nodes,RECENTS),'Visão | Recentes não confirmado.')
    if stage=='perfil':
        check(feed_visible(nodes) or find(nodes,['instagram','pesquisar','search'],['feed_tab','home_tab']),
              'Visão | Navegação do Instagram não confirmada.')

    # Nada enviado pelo modelo pode criar coordenadas fora de um controle atual.
    # A análise de imagem também não supera uma ação perigosa no mesmo local.
    def safe_location(px,py):
        for n,(l,t,r,b) in boxes:
            if not l<=px<r or not t<=py<b: continue
            info=' '.join(label(n)+[player_id(n).casefold()])
            check(not re.search(r'compartilhar|publicar|rascunho|enviar|excluir|descartar|seguir|permitir|comprar'
                                r'|\b(share|post|publish|send|delete|discard|allow|follow|save draft)\b'
                                r'|(?:share|post|publish|send|delete)_button',info),
                  'Visão | Ação proibida no ponto indicado.')
            if stage=='primeira':
                check(not re.search(r'v[ií]deo|\bc[aâ]mera\b|camera_button|\.mp4|\d+:\d{2}',info),
                      'Visão | Primeira posição incompatível com foto.')

    safe_location(x,y)
    standard={
        'avancar':{'avançar','avancar','next','continuar','continue','próximo','proximo'},
        'legenda':CAPTION_HINTS,'capa':EDIT_COVER|{'alterar capa','change cover','capa','cover'},
        'rolo':CAMERA_ROLL|{'adicionar da galeria','escolher da galeria','choose from gallery'},
        'primeira':{'foto','imagem','photo','image'},'concluir':{'concluir','concluído','confirmar','pronto','done','✓','✔'},
        'perfil':{'perfil','profile','seu perfil','your profile','aba perfil','profile tab'}
    }[stage]
    matches=set()
    for n,(l,t,r,b) in boxes:
        if not l<=x<r or not t<=y<b: continue
        info=' '.join(label(n)+[player_id(n).casefold()])
        if n.get('enabled')!='true' or b-t>h*(.32 if stage=='primeira' else .18): continue
        if stage=='avancar' and r-l>w*.52: continue
        if stage=='primeira' and not (l<=w*.06 and .20*w<=r-l<=.53*w and .06*h<=t<=.22*h): continue
        words={s.rstrip(' →➜➔>…').removesuffix(', botão').removesuffix(', button').strip() for s in label(n) if s}
        named=bool(words and words<=standard)
        if stage=='legenda': named=any(caption_hint(s) for s in words)
        if stage=='primeira': named=bool(re.search(r'foto|photo|imagem|image',info))
        if stage=='avancar' and not named:
            if words or not (video_editor(nodes) or find(nodes,['editar vídeo','editar video','edit video'])
                             or re.search(r'(clips|reel).*next|next_button',info)): continue
        if not named and (words or n.get('clickable')!='true'): continue
        if stage=='legenda' and n.get('class')=='android.widget.EditText' and n.get('text','').strip() and not named: continue
        cx,cy=(l+r)//2,(t+b)//2
        if abs(cx-x)>w*.15 or abs(cy-y)>h*.065: continue
        matches.add((cx,cy))
    if not matches and stage=='avancar' and confirm_advance:
        # Uma superfície pode conter os botões desenhados pelo app sem nós acessíveis.
        # Nunca use a imagem para sobrepor um controle desativado ou contraditório.
        check(any(r-l>=w*.90 and b-t>=h*.72 and l<=x<r and t<=y<b for _,(l,t,r,b) in boxes)
              and not next_buttons(nodes) and not find(nodes,REEL_TITLES),
              'Visão | Nenhum controle compatível na leitura atual. Sem toque.')
        def no_conflict(px,py):
            for n,(l,t,r,b) in boxes:
                if l<=px<r and t<=py<b:
                    check(n.get('enabled')=='true' and not any(label(n)),
                          'Visão | Controle incompatível sobre o botão. Sem toque.')
        no_conflict(x,y)
        point=confirm_advance(reading)
        safe_location(*point)
        no_conflict(*point)
        return point
    check(matches,'Visão | Nenhum controle compatível na leitura atual. Sem toque.')
    # Texto e contêiner podem indicar o mesmo controle.
    check(max(a for a,_ in matches)-min(a for a,_ in matches)<=w*.05 and
          max(b for _,b in matches)-min(b for _,b in matches)<=h*.035,
          'Visão | Mais de um controle possível no ponto indicado.')
    chosen=min(matches,key=lambda p:(p[0]-x)**2+(p[1]-y)**2)
    safe_location(*chosen)
    return chosen


class Instagram:
    def __init__(self,phone,user,*,auto_name=None):
        self._fast_disabled=False
        self.shell=phone.shell
        self.user=user
        self.auto_name=auto_name
        self.advisor=ScreenAdvisor()
        self.vision=visao.Vision(phone)
        self.ready_caption=None
        self.cover_confirmed=False
        self.preview_warning=False
        self.footer_moved=False
        self.last_form=None
        self.paste_caption=None
    def _capture(self,chunked,allow_resolver=False,player=False,reveal=None,downloads=False,detail=False,
                 *,guarded=False,windows=False):
        # O modo rápido altera só o transporte. Caminhos com gestos, janelas
        # especiais ou recuperação de foco continuam integralmente no padrão.
        fast=(os.getenv('LEITURA_RAPIDA')=='SIM' and not self._fast_disabled
              and chunked and not windows and not guarded and reveal is None)
        args=(chunked,allow_resolver,player,reveal,downloads,detail,guarded,windows)
        if fast:
            try:
                return self._transfer_screen(*args,FAST_BLOCK)
            except _ShortTransfer:
                self._fast_disabled=True
                print('Leitura rápida | resposta incompleta. Voltando ao padrão nesta sessão.',flush=True)
                # Refaça somente a leitura, com um arquivo novo e sem misturar blocos.
        return self._transfer_screen(*args,BLOCK)

    def _transfer_screen(self,chunked,allow_resolver,player,reveal,downloads,detail,guarded,windows,block):
        path='/data/local/tmp/meme_'+secrets.token_hex(8)+'.xml'
        inline=chunked and not windows and os.getenv('OTIMIZAR')=='SIM'
        cleaned=False
        def read_block(cmd,index):
            nonlocal cleaned
            try:
                raw=self.shell(cmd)
            except (OSError,RuntimeError) as exc:
                if block>BLOCK: self._fast_disabled=True
                raise
            # Erros explícitos do Android seguem as regras normais de foco e permissão.
            if block>BLOCK and (not raw or 'MPERR:' not in raw):
                if not raw or not raw.rstrip().endswith((':MPDEL',':MPEND')):
                    raise _ShortTransfer('resposta grande cortada ou ausente')
            # Mesmo tamanho de resposta. Só dispense a limpeza extra com confirmação.
            if inline and raw and raw.rstrip().endswith(':MPDEL'):
                cleaned=True
                raw=raw.rstrip()[:-6]+':MPEND'
            try:
                return unpack_block(raw,index)
            except ScreenError as exc:
                if block>BLOCK and 'MPERR:' not in raw:
                    raise _ShortTransfer('bloco de transporte inválido') from exc
                raise
        try:
            cmd=capture_command(path,chunked,detailed=downloads or player or reveal is not None or detail,
                                guarded=guarded,windows=windows,block=block)
            if player and reveal is not None: cmd=reveal_player(*reveal)+cmd
            fmt,size,data=read_block(cmd,0)
            if not 0<size<=MAX_XML: raise ScreenError('tamanho de captura inválido')
            if chunked:
                if size>BLOCK*MAX_BLOCKS: raise ScreenError('captura acima do limite de blocos')
                parts=[data]
                if len(data)!=min(size,block): raise _ShortTransfer('primeiro bloco incompleto')
                for index in range(1,(size+block-1)//block):
                    cmd=(f'echo MPUI:{fmt}:{size}:{index}:; '
                         f'dd if={path}.bin bs={block} skip={index} count=1 2>/dev/null | base64; '
                         'echo :MPEND')
                    if inline and (index+1)*block>=size:
                        cmd=cmd.removesuffix('echo :MPEND')+f'if rm -f {path}.bin; then echo :MPDEL; else echo :MPEND; fi'
                    code,total,part=read_block(cmd,index)
                    if code!=fmt or total!=size or len(part)!=min(block,size-index*block):
                        raise _ShortTransfer('bloco de tela incompleto ou divergente')
                    parts.append(part)
                data=b''.join(parts)
            if len(data)!=size: raise ScreenError('captura incompleta')
            nodes=parse_screen(fmt,data,allow_resolver,player,downloads,windows=windows)
            if block>BLOCK:
                print('Leitura rápida |',size,'bytes | blocos',len(parts),
                      '| padrão',(size+BLOCK-1)//BLOCK,flush=True)
            return nodes
        except (OSError,RuntimeError):
            raise ScreenError('falha de comunicação com exeCommand') from None
        finally:
            if chunked and not cleaned:
                try:
                    self.shell(f'rm -f {path}.bin')
                except (OSError,RuntimeError):
                    print('Aviso. Não foi possível confirmar a remoção da captura temporária.')

    def _recover_window(self,step):
        print(f'Tela | {step} | consultando janelas do Android uma vez, sem novo toque.',flush=True)
        time.sleep(2)
        try:
            nodes=self._capture(chunked=True,windows=True)
        except ScreenError as exc:
            raise RuntimeError(f'Falha ao ler a tela de {step}. Leitura alternativa | {exc}.') from None
        visual_guard(nodes)
        if step=='Novo reel':
            check(find(nodes,REEL_TITLES) and not next_buttons(nodes) and not feed_visible(nodes)
                  and cover_find(nodes,EDIT_COVER) and publish_screen(nodes),
                  'Tela | A janela recuperada não confirma Novo reel. Avançar não será repetido.')
        print(f'Tela | {step} | leitura recuperada | elementos',len(nodes),flush=True)
        return nodes

    @measured_screen
    def screen(self,step='Instagram',allow_resolver=False,player=False,reveal=None,downloads=False):
        self.last_form=None
        nodes=self._read_screen(step,allow_resolver,player,reveal,downloads)
        if step in CREATION_READS or step=='conferência final de Novo reel':
            self.last_form=(step,nodes)
        return nodes

    def _read_screen(self,step,allow_resolver,player,reveal,downloads):
        can_recover=(step in CREATION_READS and os.getenv('MODO') in PLAYER_MODES
                     and os.getenv('VIA_DOWNLOADS')=='SIM' and os.getenv('VIA_PLAYER')=='SIM'
                     and not (allow_resolver or player or downloads) and reveal is None)
        opening=(step=='abertura do Instagram' and os.getenv('MODO') in PLAYER_MODES
                 and os.getenv('VIA_DOWNLOADS')=='SIM' and os.getenv('VIA_PLAYER')=='SIM'
                 and not (allow_resolver or player or downloads) and reveal is None)
        retry_root=False
        idle_count=0
        limit=5 if opening else 2
        for attempt in range(1,limit+1):
            point=reveal if attempt==1 else None
            if point is None:
                delay=(3,3,4,5,6)[attempt-1] if opening else (3 if attempt==1 else 2)
                time.sleep(4 if retry_root else delay)
            try:
                # Na prévia pelo player, use blocos já na primeira leitura das telas grandes.
                # Preserve a leitura completa feita logo após o toque, mesmo se
                # a barra desaparecer enquanto o PhoneGrid devolve os blocos.
                # Na rota de Downloads, preserve os rótulos e o foco do campo mesmo
                # sem IA. Ler a hierarquia local não requer capturar nem enviar imagens.
                complete=visao.enabled() or os.getenv('VIA_DOWNLOADS')=='SIM'
                blocks=(complete and not player) or downloads or (player and allow_resolver) or point is not None or attempt>=2 or (os.getenv('VIA_PLAYER')=='SIM' and
                                       step in ('perfil','editor do Reel','Novo reel','conferência da legenda'))
                return self._capture(chunked=blocks,allow_resolver=allow_resolver,player=player,
                                     reveal=point,downloads=downloads,guarded=retry_root,detail=complete and attempt==1
                                     and step not in ('abertura do Instagram','perfil'))
            except PlayerBlocked as exc:
                raise RuntimeError(str(exc)) from None
            except ScreenError as exc:
                print(f'Tela | {step} | tentativa {attempt}/{limit} | {exc}',flush=True)
                if opening and str(exc)=='tela em movimento':
                    idle_count+=1
                    if idle_count==limit:
                        raise OpeningBusy('Abertura do Instagram em movimento.') from None
                if can_recover and isinstance(exc,MissingRoot):
                    if attempt==limit:
                        return self._recover_window(step)
                    retry_root=True
                    print('Tela | aguardando 4 s e conferindo o foco sem repetir a ação.',flush=True)
                if attempt==limit:
                    raise RuntimeError(f'Falha ao ler a tela de {step}. {exc}.') from None
    def tap(self,node):
        b=bounds(node)
        check(b,'Botão fora da tela')
        self.shell(f'input tap {(b[0]+b[2])//2} {(b[1]+b[3])//2}')
    def _open_profile_link(self):
        check(os.getenv('MODO')=='previa' and os.getenv('AUTORIZAR','NAO')=='NAO'
              and re.fullmatch('[a-z0-9_][a-z0-9._]{0,29}',self.user),
              'Perfil direto indisponível. Prévia interrompida.')
        print('Abertura | tela ainda em movimento. Tentando abrir o perfil no próprio Instagram.',flush=True)
        cmd=(visao.FOCUS+' && am start -W -a android.intent.action.VIEW '
             +'-d https://www.instagram.com/'+self.user+'/ -p '+APP+' 2>&1')
        result=self.shell(cmd)
        check(re.search(r'(?im)^status:\s*ok\s*$',result)
              and not re.search('exception|error:|timeout|unable to resolve|permission denial',result,re.I),
              'Abertura direta não confirmada. Confira o perfil no celular.')
        time.sleep(3)
        try:
            nodes=self._capture(chunked=True,windows=True)
        except ScreenError as exc:
            raise RuntimeError('Perfil direto sem leitura segura | '+str(exc)) from None
        visual_guard(nodes)
        return nodes

    def _recover_opening(self):
        print('Abertura | lendo a janela ativa do Instagram sem tocar na tela.',flush=True)
        try:
            nodes=self._capture(chunked=True,windows=True)
        except ScreenError as exc:
            if str(exc)=='tela em movimento' and os.getenv('MODO')=='previa':
                return self._open_profile_link()
            raise RuntimeError('Abertura sem leitura segura | '+str(exc)) from None
        visual_guard(nodes)
        if find(nodes,['editar perfil','edit profile']):
            return nodes
        tabs=find(nodes,['perfil','profile','seu perfil','your profile'],['profile_tab'])
        tab=unique(tabs,'aba de perfil na janela ativa')
        self._focused_tap(center(tab))
        return self.screen('perfil')

    def profile(self):
        self.shell('monkey -p '+APP+' -c android.intent.category.LAUNCHER 1')
        try:
            nodes=self.screen('abertura do Instagram')
        except OpeningBusy:
            nodes=self._recover_opening()
        else:
            tabs=find(nodes,['perfil','profile','seu perfil','your profile'],['profile_tab'])
            if not tabs and visao.enabled(): self._visual_tap('perfil',nodes)
            else: self.tap(unique(tabs,'aba de perfil'))
            nodes=self.screen('perfil')
        check(find(nodes,['editar perfil','edit profile']),'Perfil próprio não confirmado')
        title=unique(find(nodes,[],['action_bar_title','action_bar_title_text','profile_header_username','action_bar_title_username']),'usuário')
        check(self.user in label(title) or '@'+self.user in label(title),'Conta divergente')
        return nodes

    def _cover_tap(self,node):
        if os.getenv('VIA_DOWNLOADS')=='SIM' or os.getenv('MODO')==REEL_MODE:
            self._focused_tap(center(node))
        else:
            self.tap(node)

    def _pick_recent(self,first):
        """Revalidar apenas quando o Android confirmou que nem chamou input tap."""
        if os.getenv('VIA_DOWNLOADS')!='SIM' and os.getenv('MODO')!=REEL_MODE:
            return self._cover_tap(first)
        def key(node):
            return (bounds(node),node.get('class'),player_id(node),tuple(label(node)))
        initial=key(first)
        for attempt in range(2):
            x,y=center(first)
            cmd=(f'{visao.FOCUS} && ready=1 || ready=0; if test "$ready" = 1; then '
                 f'if input tap {x:d} {y:d}; then echo MPVISOK; else echo MPPHOTOERR; fi; '
                 'else echo MPPHOTOSKIP; fi')
            result=self.shell(cmd)
            if result=='MPVISOK': return
            if result=='MPPHOTOERR':
                raise RuntimeError('Capa | Android indicou erro no toque da foto. Sem repetição.')
            check(result=='MPPHOTOSKIP',
                  'Capa | toque da foto sem confirmação. Estado incerto. Sem repetição.')
            check(attempt==0,'Capa | foco do Instagram não confirmado duas vezes. Nenhum toque na foto.')
            print('Capa | foco não confirmado antes do toque. Relendo Recentes em 2 segundos.',flush=True)
            time.sleep(2)
            nodes=self.screen('rolo da câmera')
            visual_guard(nodes)
            check(cover_state(nodes)=='recentes','Capa | álbum mudou. Nenhum toque na foto.')
            first=first_recent_photo(nodes)
            check(key(first)==initial,'Capa | primeira miniatura mudou. Nenhum toque na foto.')
            print('Capa | primeira miniatura reconferida. Verificando foco novamente.',flush=True)

    def _open_roll(self,nodes,caption,*,before_text=False):
        visual_guard(nodes)
        choices=cover_find(nodes,EDIT_COVER)
        original=None
        if not choices and visao.enabled() and not before_text:
            self._visual_tap('capa',nodes,caption)
        else:
            original=checked_edit_cover(nodes,choices)
            print('Capa | Editar capa | posição',bounds(original),'| ponto',center(original),flush=True)
            self._cover_tap(original)
        print('Capa | Editar capa acionado. Conferindo a tela.',flush=True)
        previous=None
        retried=False
        for attempt in range(1,5):
            nodes=self.screen('editar capa')
            state,target,source=roll_target(nodes,attempt)
            if state=='recentes':
                print('Capa | Recentes já aberto. Sem novo toque no rolo.',flush=True)
                return nodes
            if target is not None and source!='rodapé':
                self._cover_tap(target)
                print('Capa | Rolo da câmera acionado por',source,flush=True)
                break
            if target is not None:
                decision=(state,bounds(target))
                if previous==decision:
                    self._cover_tap(target)
                    print('Capa | Botão único no rodapé confirmado em duas leituras.',flush=True)
                    break
            elif state=='novo reel':
                # Um primeiro toque pode só fechar o teclado. Nunca tente outra
                # vez na tela de publicação sem reconfirmar os mesmos controles.
                check(not retried and original is not None and caption and os.getenv('MODO')=='previa',
                      'Capa | Editar capa não abriu. Continuamos em Novo reel.')
                button=checked_edit_cover(nodes,cover_find(nodes,EDIT_COVER))
                if before_text: blank_reel(nodes,caption)
                else: completed_reel(nodes,caption)
                check(bounds(button)==bounds(original) and not cover_find(nodes,CROP_LABELS|CAMERA_ROLL|RECENTS),
                      'Capa | A tela de Novo reel mudou. Nenhum novo toque.')
                decision=(state,bounds(button))
                if previous==decision and attempt<=2:
                    self._cover_tap(button)
                    print('Capa | Novo reel permaneceu igual. Editar capa acionado uma segunda vez.',flush=True)
                    retried=True
                    previous=None
                    continue
            else:
                decision=(state,None)
            if attempt >= (4 if retried else 2):
                if state=='editar capa' and source is None and visao.enabled():
                    self._visual_tap('rolo',nodes,caption)
                    break
                raise RuntimeError('Capa | Rolo da câmera sem confirmação. Última tela '+state+'. Nenhuma foto escolhida.')
            previous=decision
            print('Capa | Aguardando a tela estabilizar. Nova leitura sem tocar.',flush=True)
        else:
            raise RuntimeError('Capa | Limite de leituras. Nenhuma foto escolhida.')
        nodes=self.screen('rolo da câmera')
        if os.getenv('CAPA')==FIRST_RECENT and cover_state(nodes) in ('editar capa','indefinida'):
            print('Capa | Aguardando Recentes sem repetir o toque no rolo.',flush=True)
            nodes=self.screen('abertura de Recentes')
        return nodes

    def cover(self,nodes,name,caption=None,*,before_text=False):
        live=os.getenv('MODO')==REEL_MODE
        phase('Capa - abrir galeria')
        nodes=self._open_roll(nodes,caption,before_text=before_text)
        visual_guard(nodes)
        if name==FIRST_RECENT:
            check(os.getenv('MODO') in PLAYER_MODES,'Primeira foto exige o fluxo autorizado')
            check(cover_state(nodes)=='recentes','Capa | Álbum Recentes não confirmado. Nenhuma foto escolhida.')
            phase('Capa - selecionar foto')
            print('Capa | Recentes confirmado. Conferindo a primeira foto.',flush=True)
            try: first=first_recent_photo(nodes)
            except RuntimeError as exc:
                if not visao.enabled() or not str(exc).startswith('Primeira miniatura de Recentes não identificada'): raise
                self._visual_tap('primeira',nodes)
            else: self._pick_recent(first)
            print('Capa | primeira miniatura de Recentes selecionada.',flush=True)
        else:
            targets=[n for n in nodes if any(name in t for t in label(n))]
            self.tap(unique(targets,'nome da capa na galeria'))
        phase('Capa - confirmar e voltar')
        nodes=self.screen('seleção da capa')
        visual_guard(nodes)
        if find(nodes,REEL_TITLES) and find(nodes,EDIT_COVER):
            check(not live and not before_text,'O Instagram voltou sem mostrar o visto da capa. Nenhuma publicação.')
            return nodes
        check(not cover_find(nodes,RECENTS),'Recentes continua aberto. Seleção da capa não confirmada.')
        try:
            if before_text:
                check(cover_state(nodes)=='editar capa' and (cover_find(nodes,CROP_LABELS) or
                      any(roll_label(s) for n in nodes for s in cover_words(n))),
                      'Capa | Não reconheci a edição da foto escolhida.')
                done=top_confirmation(nodes,EDIT_COVER,'Capa')
            else: done=cover_done(nodes)
        except RuntimeError as exc:
            if before_text or not visao.enabled() or 'confirmação de capa (alvos encontrados 0)' not in str(exc): raise
            self._visual_tap('concluir',nodes)
        else:
            if live:
                header=unique(same_control(cover_find(nodes,EDIT_COVER)),'título de Editar capa')
                x,y=center(done)
                left,top,right,bottom=bounds(header) or (0,0,0,0)
                width=max(box[2] for _,box in visible_boxes(nodes))
                check(x>=width*.75 and x>right and top<=y<=bottom,'Visto da capa fora da barra superior.')
            self._cover_tap(done)
        print('Capa | visto acionado uma vez. Conferindo o retorno a Novo reel.',flush=True)
        nodes=self.screen('retorno da capa')
        if not find(nodes,REEL_TITLES) and cover_state(nodes)=='editar capa':
            nodes=self.screen('retorno da capa')
        visual_guard(nodes)
        check(find(nodes,REEL_TITLES) and cover_find(nodes,EDIT_COVER),'Não retornou a Novo reel após a capa')
        return nodes

    def _visual_tap(self,stage,nodes,caption=None,reading=None):
        visual_guard(nodes)
        if reading is None: reading=self.vision.read(stage,nodes)
        check(reading.target==stage,'Visão | Sem alvo seguro para '+stage+'. Nenhum toque.')
        fresh=self.screen('confirmação visual de '+stage)
        point=visual_point(stage,reading,fresh,caption,self.vision.confirm_advance)
        self.vision.tap(reading,stage,point)

    def _visual_editor(self,nodes,caption):
        # Só depois da escolha de Reels pelo player. Nunca repetir Avançar.
        for attempt in range(2):
            visual_guard(nodes)
            if feed_visible(nodes): return nodes,True
            if caption_fields(nodes,caption) or (find(nodes,REEL_TITLES) and
                    (find(nodes,EDIT_COVER) or publish_screen(nodes))):
                return nodes,False
            advance=editor_next(nodes)
            strong=bool(video_editor(nodes) or editor_pair(nodes))
            print('Tela de Avançar | ferramentas',int(video_editor(nodes)),'| Editar vídeo e Avançar',
                  int(editor_pair(nodes)),'| Avançar',len(next_buttons(nodes)),flush=True)
            check(not publish_screen(nodes) and not find(nodes,EDIT_COVER)
                  and not any(n.get('class')=='android.widget.EditText' for n in nodes),
                  'Tela incompatível com Avançar. Nenhum toque.')
            if strong and len(advance)==1:
                self._focused_tap(center(advance[0]))
                print('Instagram | editor confirmado localmente. Avançar tocado.',flush=True)
                return self.screen('Novo reel'),False
            check(attempt==0,'Visão | Editor ainda não confirmado após esperar. Nenhum toque.')
            check(visao.enabled(),'Avançar ambíguo. Sem toque com a visão desligada.')
            reading=self.vision.read('avancar',nodes)
            if reading.screen=='feed': return nodes,True
            if reading.screen=='carregando':
                print('Visão | aguardando o carregamento sem repetir o compartilhamento.',flush=True)
                nodes=self.screen('editor do Reel')
                continue
            if reading.screen=='novo_reel':
                return self.screen('Novo reel'),False
            self._visual_tap('avancar',nodes,reading=reading)
            return self.screen('Novo reel'),False

    def _suggest(self,nodes,goal):
        if os.getenv('IA_TELA')!='SIM': return []
        # A IA recebe só rótulos filtrados. O alvo precisa existir na tela atual.
        candidates=[n for n in nodes if bounds(n) and n.get('enabled')=='true'
                    and n.get('visible-to-user')!='false' and n.get('class')!='android.widget.EditText'
                    and n.get('clickable')=='true' and n.get('password')!='true']
        index=self.advisor.choose(goal,[' '.join(s for s in label(n) if s) for n in candidates])
        if index is None: return []
        return [candidates[index]]

    def _from_downloads(self,uri):
        # A conferência no shell não prova que o player consegue ler a URI.
        # Abra pelo app Arquivos para o Android cuidar do encaminhamento.
        name=os.getenv('REUSAR_MP4','').strip()
        if name=='AUTO':
            check(auto_preview() and self.auto_name,'AUTO | Sem arquivo verificado para a prévia.')
            name=self.auto_name
        check(os.getenv('MODO') in PLAYER_MODES and os.getenv('LIMPAR','NAO')=='NAO'
              and os.getenv('DOCUMENTOS_DIRETO')=='SIM' and is_video_document(uri)
              and uri==DOCUMENT_BASE+name,'MP4 de Downloads divergente da cópia conferida.')
        print('Downloads | abrindo o app Arquivos do Android.',flush=True)
        result=self.shell('am start -W -a android.intent.action.VIEW_DOWNLOADS 2>&1')
        check(re.search(r'Status:\s*ok\b',result,re.I) and
              not re.search(r'exception|permission denial|error:|error type|timeout',result,re.I),
              'O Android não conseguiu abrir Downloads.')
        files=self.screen('lista de Downloads',downloads=True)
        self.tap(download_item(files,name))
        print('Downloads | título exato tocado. Conferindo o player.',flush=True)

    def _direct_player(self,uri):
        # Um novo player para o conteúdo já conferido, sem escolher arquivos por posição.
        command=('am start -W -a android.intent.action.VIEW -d '+uri+
                 ' -t video/mp4 -n '+PLAYER+'/.app.MovieActivity -f 0x18000000'
                 ' --grant-read-uri-permission --ez android.intent.extra.finishOnCompletion false 2>&1')
        result=self.shell(command)
        check(not re.search(r'exception|permission denial|error:|error type|not started|timeout',result,re.I)
              and re.search(r'Status:\s*ok\b',result,re.I),
              'Não foi possível iniciar o player Gallery3D com o vídeo. Confira o app de vídeo do aparelho.')

    def _player_target(self,uri):
        if os.getenv('VIA_DOWNLOADS')=='SIM':
            self._from_downloads(uri)
        else:
            self._direct_player(uri)
        # No Gallery3D, pausar revela os controles e evita que sumam durante a leitura.
        if 'MPPaused' not in self.shell(PLAYER_PAUSE):
            print('Player | comando de pausa inicial sem confirmação.',flush=True)
        nodes=self.screen('controles do player',player=True)
        for attempt in range(2):
            check_player_controls(nodes)
            shortcut,anonymous=player_shortcut(nodes)
            if shortcut is not None:
                self.tap(shortcut)
                print('Player | atalho Reels identificado.',flush=True)
                return
            # O atalho favorito pode ter mudado para Mensagens ou outro aplicativo.
            # Só o botão de expansão é usado quando o atalho não identifica Reels.
            expand=find(nodes,[],['expand_activities_button'])
            if not expand:
                expand=find(nodes,['compartilhar com','compartilhar via','compartilhar','share with','share via','share'])
                expand=[n for n in expand if 'default_activity_button' not in n.get('resource-id','')]
            if expand:
                self.tap(unique(expand,'menu de compartilhamento do player'))
                print('Player | abertura do menu solicitada.',flush=True)
                return self._player_menu(anonymous)
            check(attempt==0,'Nenhum atalho Reels ou menu de compartilhar após o toque no player.')
            center=player_center(nodes,self.shell)
            nodes=self.screen('controles após toque central',player=True,reveal=center)

    def _player_menu(self,anonymous):
        expanded=scrolled=reread=False
        for _ in range(4):  # uma expansão, uma rolagem e uma releitura no máximo
            nodes=self.screen('menu do player',allow_resolver=True,player=True)
            check(not any(player_id(n) in {'alertTitle','button1','button2','button3','message'}
                          or n.get('class')=='android.widget.EditText' for n in nodes),
                  'Aviso ou campo de texto no menu do player. Nenhum destino escolhido.')
            view,rows=chooser_rows(nodes)
            options=rows or nodes
            feed=share_matches(options,{'feed','instagram feed','feed do instagram'})
            stories=share_matches(options,{'stories','story','instagram stories','stories do instagram'})
            formats=feed or stories
            reels=share_matches(options,REEL_DESTINATIONS)
            more=share_matches(options,MORE_DESTINATIONS)
            print('Menu | etapa', 'rolagem' if scrolled else 'ampliado' if expanded else 'inicial',
                  '| lista nativa',int(view is not None),'| títulos',sum(player_id(n)=='title' for n in nodes),
                  '| Ver tudo',len(more),'| Reels',len(reels),
                  '| Feed',len(feed),'| Stories',len(stories),flush=True)
            if view is None and find(nodes,[],['surface_view','expand_activities_button','movie_view_root']):
                check(not reread,'Menu não apareceu. O Android ainda mostra o player.')
                print('Menu | player ainda visível. Relendo sem repetir o toque.',flush=True)
                reread=True
                continue
            if formats and not reels:
                reels=self._suggest(options,'reels')
            if reels and (formats or rows):
                self.tap(unique(reels,'Reels no menu do player'))
                print('Player | Reels escolhido no menu.',flush=True)
                return
            if more and not expanded:
                check(rows or is_resolver(nodes) or formats or
                      share_matches(nodes,{'bluetooth','quick share','mensagens','messages'}|CHOOSER_LABELS)
                      or (all(n.get('package')==PLAYER for n in nodes) and player_id(more[0])=='title'),
                      'Menu de compartilhamento não confirmado. Nenhum destino escolhido.')
                self.tap(unique(more,'Ver tudo no player'))
                print('Menu | Ver tudo acionado.',flush=True)
                expanded=True
                continue
            if rows and view.get('scrollable')=='true' and not scrolled:
                l,t,r,b=bounds(view)
                check(b-t>=120 and r-l>=60,'Lista muito pequena para rolar com segurança.')
                x=(l+r)//2
                self.shell(f'input swipe {x} {b-(b-t)//5} {x} {t+(b-t)//5} 400')
                print('Menu | procurando mais destinos na lista.',flush=True)
                scrolled=True
                continue
            if (anonymous is not None and not scrolled and not more and not reels and feed and stories
                    and len(rows)>=3 and view.get('scrollable')!='true'):
                return self._verify_favorite(anonymous,rows)
            raise RuntimeError('Menu sem destino Reels confirmado. Nenhum destino escolhido.')
        raise RuntimeError('Limite de leituras do menu atingido. Nenhum destino escolhido.')

    def _verify_favorite(self,button,ordinary):
        # ActivityChooserView esconde o favorito no menu comum. Ao manter o
        # botão pressionado, o Android o insere antes dos mesmos outros títulos.
        def same_shortcut(n):
            return (n is not None and n.get('resource-id')=='android:id/default_activity_button'
                    and n.get('clickable')=='true' and n.get('long-clickable')=='true'
                    and bounds(n) and bounds(n)==bounds(button) and label(n)==label(button))
        def back_to_player():
            self.shell('input keyevent KEYCODE_BACK')
            controls=self.screen('retorno ao player',player=True)
            check_player_controls(controls)
            native=[n for n in controls if n.get('resource-id')=='android:id/default_activity_button']
            check(len(native)==1,'Atalho padrão ausente ou duplicado ao voltar. Nenhum destino escolhido.')
            check(native[0].get('enabled')=='true' and bounds(native[0]),
                  'Atalho padrão desativado ou sem posição ao voltar. Nenhum destino escolhido.')
            # Ao abrir o menu, o Android pode preencher a descrição antes vazia.
            # Um destino explícito é avaliado na tela atual, sem usar o ponto antigo.
            named,current=player_shortcut(controls)
            if named is not None:
                check(named is native[0] and named.get('clickable')=='true',
                      'Atalho padrão de Reels sem toque confirmado. Nenhum destino escolhido.')
                print('Player | Reels identificado ao voltar ao player.',flush=True)
                return named,True
            check(current is not None,'O atalho do player mudou para outro destino. Nenhum destino escolhido.')
            check(same_shortcut(current) and len(find(controls,[],['expand_activities_button']))==1,
                  'Atalho sem nome ou menu mudou de posição ou estado. Nenhum destino escolhido.')
            return current,False
        check(same_shortcut(button),'Atalho sem identificação segura. Nenhum destino escolhido.')
        print('Menu | conferindo se o atalho do player aponta para Reels.',flush=True)
        current,identified=back_to_player()
        if identified:
            self.tap(current)
            return
        check(self.shell(inspect_shortcut_command(current))=='MPInspected',
              'Android sem confirmação da inspeção do atalho. Nenhum destino escolhido.')
        inspection=self.screen('identificação do atalho',player=True,allow_resolver=True)
        _,rows=chooser_rows(inspection)
        prefix=[share_labels(n) for n in ordinary[:2]]
        check(len(rows)>=3 and all(prefix) and prefix[0]!=prefix[1]
              and share_labels(rows[0]) and share_labels(rows[0])<=REEL_DESTINATIONS
              and len(share_matches(rows,REEL_DESTINATIONS))==1
              and [share_labels(n) for n in rows[1:3]]==prefix,
              'Não foi possível confirmar Reels como atalho. Nenhum destino escolhido.')
        # Saia sem selecionar nenhuma linha no menu de preferência.
        current,identified=back_to_player()
        self.tap(current)
        if not identified:
            print('Player | atalho Reels confirmado pelas duas listas.',flush=True)

    def _via_player(self,uri,caption):
        check(os.getenv('MODO') in PLAYER_MODES and os.getenv('LIMPAR','NAO')=='NAO',
              'Player exige o fluxo autorizado sem limpeza')
        for attempt in (1,2):
            print(f'Player | abrindo o MP4 conferido. Tentativa {attempt}/2.',flush=True)
            self._player_target(uri)
            nodes=self.screen('editor do Reel')
            if cover_first() or visao.enabled() or os.getenv('MODO')==REEL_MODE or len(next_buttons(nodes))>1:
                nodes,feed=self._visual_editor(nodes,caption)
                if not feed and not visao.enabled():
                    check(caption_fields(nodes,caption),
                          'Campo de legenda não identificado. Avançar não será repetido.')
            else: feed=feed_visible(nodes)
            if not feed: return nodes,True
            check(attempt==1,'O player abriu o feed duas vezes. Operação encerrada.')
            print('Player | feed reconhecido. Reabrindo o MP4 pelo player.',flush=True)

    def _open_video(self,uri,caption):
        if os.getenv('VIA_PLAYER')=='SIM':
            return self._via_player(uri,caption)
        preview=os.getenv('MODO')=='previa'
        component=None
        if preview:
            try:
                output=self.shell('cmd package query-activities --components '+SEND+' -p '+APP+' 2>&1')
                component=reel_component(output)
            except (OSError,RuntimeError):
                print('Instagram | consulta de destinos indisponível.')
        target=("-n '"+component+"'") if component else '-p '+APP
        print('Instagram | destino direto de Reels.' if component else
              'Instagram | verificando a opção Reels no compartilhamento.',flush=True)
        encoded=base64.b64encode(caption.encode()).decode()
        extra=' --es android.intent.extra.TEXT "$(echo '+encoded+' | base64 -d)"'
        command=('am start '+SEND+' --eu android.intent.extra.STREAM '+uri+
                 ' --grant-read-uri-permission '+target+extra+' 2>&1')
        # Repita só a abertura do mesmo MP4, somente na prévia e apenas no feed.
        for attempt in range(2 if preview else 1):
            result=self.shell(command)
            check(not re.search(r'exception|permission denial|error:|error type',result,re.I),
                  'O Android recusou a abertura do vídeo no Instagram.')
            selected=bool(component)
            expanded=chose_item=once=False
            for _ in range(5):
                nodes=self.screen('editor do Reel',allow_resolver=preview)
                system=any(n.get('package') in RESOLVERS for n in nodes)
                if not system and feed_visible(nodes):
                    check(preview and attempt==0,'O Instagram voltou ao feed. Editor não confirmado.')
                    print('Instagram | feed reconhecido. Tentando abrir o mesmo vídeo mais uma vez.',flush=True)
                    break
                options=find(nodes,REEL_NAMES)
                formats=find(nodes,['stories','story','instagram stories'])
                if system: formats+=find(nodes,['feed','instagram feed'])
                resolver=system and is_resolver(nodes)
                if resolver and chose_item and not once:
                    buttons=find(nodes,['só uma vez','apenas uma vez','just once','somente uma vez'],['button_once'])
                    if buttons and find(nodes,['sempre','always'],['button_always']):
                        self.tap(unique(buttons,'abrir uma vez'))
                        once=True
                        continue
                if not chose_item and options and (formats or resolver):
                    self.tap(unique(options,'destino Reels'))
                    print('Instagram | Reels escolhido no seletor.',flush=True)
                    chose_item=selected=True
                    continue
                if system and resolver and not expanded and not chose_item:
                    more=find(nodes,['ver tudo','ver mais','see all','show all','more'])
                    if more:
                        self.tap(unique(more,'expandir destinos'))
                        expanded=True
                        continue
                check(not system,'Janela do Android sem destino Reels inequívoco. Nenhuma opção escolhida nesta tela.')
                return nodes,selected
            else:
                raise RuntimeError('O seletor não abriu o editor do Reel.')
        raise RuntimeError('Editor do Reel não confirmado.')

    def _type_caption(self,caption,original=None):
        """Só tente novamente quando o aparelho confirmar que não executou input text."""
        if self.paste_caption is not None:
            check(cover_first() and self.cover_confirmed and original is not None,
                  'Colagem | capa ou campo ainda não confirmado.')
            check_empty_caption(original)
            self._focused_tap(center(original))
            active=self.screen('entrada da legenda')
            check(caption_entry(active)=='foco','Colagem | sem campo de legenda ativo. Nenhum texto enviado.')
            field=unique([n for n in active if n.get('focused')=='true' and editable(n)
                          and n.get('enabled')=='true' and bounds(n)],'campo de colagem')
            check_empty_caption(field)
            check(caption_mark(field) and not COVER_DANGEROUS.search(action_id(field)),
                  'Colagem | campo inesperado. Nenhum texto enviado.')
            self.paste_caption(caption,center(field))
            return
        check(TYPEABLE_CAPTION.fullmatch(caption),
              'Instagram ignorou o texto Unicode. Teste a legenda simples sem emojis ou acentos.')
        if original is not None:
            check_empty_caption(original)
            if cover_first(): self._focused_tap(center(original))
            else: self.tap(original)
        for attempt in (1,2):
            direct=attempt==1 and original is not None and original.get('class')=='android.widget.EditText'
            active=[] if direct else self.screen('entrada da legenda')
            proof='teclado' if direct else caption_entry(active)
            try:
                status=self.shell(caption_command(caption,proof))
            except (OSError,RuntimeError):
                raise RuntimeError('Legenda | Resposta de digitação perdida. Sem repetir o texto.') from None
            if status=='MPCAPTYPED':
                print('Legenda | digitação enviada uma vez. Confirmação por',proof,flush=True)
                return
            check(status in ('MPCAPCLOSED','MPCAPUNKNOWN','MPCAPNOHINT'),
                  'Legenda | Foco ou digitação sem confirmação. Sem repetição.')
            print('Legenda |',{'MPCAPCLOSED':'teclado fechado','MPCAPUNKNOWN':'teclado sem confirmação',
                               'MPCAPNOHINT':'teclado sem identificação de legenda'}[status],flush=True)
            # Somente se o campo vazio está no mesmo lugar em Novo reel e o teclado está fechado.
            if (attempt==1 and status=='MPCAPCLOSED' and original is not None
                    and find(active,REEL_TITLES) and find(active,EDIT_COVER)):
                same=caption_fields(active,caption)
                if len(same)==1 and bounds(same[0])==bounds(original) and label(same[0])==label(original):
                    if cover_first(): blank_reel(active,caption)
                    check_empty_caption(same[0])
                    print('Legenda | campo ainda fechado. Reabrindo uma única vez.',flush=True)
                    self._focused_tap(center(same[0]))
            if attempt==1:
                print('Legenda | aguardando a entrada. Nova leitura sem digitar.',flush=True)
        raise RuntimeError('Legenda | Entrada não confirmada após duas leituras. Nenhum texto digitado.')

    def _after_caption(self,caption):
        # Voltar só com o teclado visível. Nunca use a tecla Enter, que pode enviar.
        cmd=(f"if dumpsys input_method 2>/dev/null | grep -Eq '{IME_VISIBLE}'; then "
             +visao.FOCUS+' && input keyevent 4 && echo MPCAPHIDDEN; else echo MPCAPOFF; fi')
        check(self.shell(cmd) in ('MPCAPHIDDEN','MPCAPOFF'),
              'Legenda | Não foi possível confirmar a saída do teclado.')
        nodes=self.screen('conferência da legenda')
        visual_guard(nodes)
        if not find(nodes,REEL_TITLES) and find(nodes,CAPTION_TITLES):
            done=caption_done(nodes,caption)
            self._focused_tap(center(done))
            print('Legenda | valor conferido e visto da legenda acionado.',flush=True)
            nodes=self.screen('retorno da legenda')
            visual_guard(nodes)
        check(find(nodes,REEL_TITLES) and not feed_visible(nodes),
              'Legenda | Não voltou a Novo reel. Nenhum novo toque.')
        checked_caption(nodes,caption)
        print('Legenda | texto completo confirmado em Novo reel.',flush=True)
        return nodes

    def _prepare_cover_first(self,nodes,caption):
        """Sequência da gravação. Os dois vistos ficam no mesmo canto em telas diferentes."""
        print('Instagram | Novo reel. Capa antes da legenda.',flush=True)
        blank_reel(nodes,caption)
        nodes=self.cover(nodes,FIRST_RECENT,caption,before_text=True)
        field=blank_reel(nodes,caption)
        self.cover_confirmed=True
        print('Capa | retorno a Novo reel confirmado. Abrindo a legenda.',flush=True)
        phase('Legenda - preencher')
        self._type_caption(caption,original=field)
        # O título pode continuar Novo reel com o teclado aberto. Voltar aqui
        # poderia remover o visto antes de o Instagram confirmar o texto.
        phase('Legenda - conferir e voltar')
        nodes=self.screen('visto da legenda')
        done=caption_done(nodes,caption,allow_inline=True)
        self._focused_tap(center(done))
        print('Legenda | texto conferido e visto acionado uma vez.',flush=True)
        nodes=self.screen('retorno da legenda')
        if not publish_screen(nodes) or (find(nodes,REEL_TITLES) and reel_header_action(nodes)):
            visual_guard(nodes)
            check(find(nodes,REEL_TITLES|CAPTION_TITLES) and not feed_visible(nodes),
                  'Legenda | Não voltou a Novo reel. Nenhum novo toque.')
            print('Legenda | aguardando o fim da edição sem repetir o visto.',flush=True)
            nodes=self.screen('retorno da legenda')
        return nodes

    def prepare(self,uri,caption,cover_name=None):
        self.ready_caption=None
        self.cover_confirmed=False
        self.preview_warning=False
        self.footer_moved=False
        visao.validate_navigation()
        live=os.getenv('MODO')==REEL_MODE
        if live:
            check(reel_authorization()==self.user and cover_name==FIRST_RECENT and is_video_document(uri),
                  'Perfil, vídeo ou capa incompatível com a publicação avulsa.')
        if cover_name==FIRST_RECENT:
            check(os.getenv('MODO') in PLAYER_MODES and os.getenv('CAPA')==FIRST_RECENT
                  and os.getenv('LIMPAR','NAO')=='NAO','Primeira foto exige o fluxo autorizado sem limpeza')
        if is_video_document(uri):
            check(os.getenv('MODO') in PLAYER_MODES and cover_name in (None,FIRST_RECENT),
                  'Documento permitido só em prévia ou no modo publicar_reel autorizado, sem capa do Drive')
        else:
            check(re.fullmatch(r'content://media/external(?:_primary)?/video/media/\d+',uri),'Vídeo inválido')
        print("Instagram | conferindo perfil.",flush=True)
        self.profile()
        print("Instagram | perfil conferido. Abrindo o vídeo.",flush=True)
        phase('Abrir vídeo, player e editor do Reel')
        nodes,reel=self._open_video(uri,caption)
        if cover_name==FIRST_RECENT and cover_first():
            check(reel and (self.paste_caption is not None or TYPEABLE_CAPTION.fullmatch(caption)),
                  'Confira o formato Reel e a legenda.')
            try:
                phase('Capa - conferir formulário')
                nodes=self._prepare_cover_first(nodes,caption)
                phase('Rodapé - conferir botões')
                if live:
                    _read_share_point(self,nodes,caption)
                    self.ready_caption=caption
                else:
                    footer=completed_reel(nodes,caption,cover_confirmed=self.cover_confirmed)
                    # Apenas informe o impedimento. A prévia nunca prepara o gesto final.
                    reason=share_obstacle(nodes,*footer,shell=self.shell)
                    if reason in ('outro controle clicável','conferência visual pendente') and self.cover_confirmed:
                        plan=_footer_scroll(nodes,*footer)
                        if plan:
                            time.sleep(1)
                            nodes=self.screen('retorno da legenda')
                            footer=completed_reel(nodes,caption,cover_confirmed=True)
                            if plan==_footer_scroll(nodes,*footer):
                                _move_footer_list(self,plan)
                                nodes=self.screen('retorno da legenda')
                                footer=completed_reel(nodes,caption,cover_confirmed=True)
                            reason=share_obstacle(nodes,*footer,shell=self.shell)
                            if not reason: print('Prévia | rodapé livre. Nenhuma publicação.',flush=True)
                    if reason:
                        self.preview_warning=True
                        print('Prévia | Compartilhar indisponível |',reason,flush=True)
                        layout_report('retorno da legenda',nodes)
            except RuntimeError:
                if self.last_form: layout_report(*self.last_form)
                raise
            print('Legenda | texto completo confirmado em Novo reel.',flush=True)
            return
        if visao.enabled() and not caption_fields(nodes,caption):
            check(find(nodes,REEL_TITLES) or (publish_screen(nodes) and find(nodes,EDIT_COVER)),
                  'Visão | Novo reel não confirmado. Avançar não será repetido.')
            self._visual_tap('legenda',nodes)
            self._type_caption(caption)
            nodes=self._after_caption(caption)
        for step in range(2):
            check(not feed_visible(nodes),'O editor saiu para o feed. Operação interrompida.')
            title=bool(find(nodes,REEL_TITLES))
            reel=reel or title
            fields=caption_fields(nodes,caption)
            if fields: break
            check(not visao.enabled() and not live,'Visão | Legenda não identificada. Nenhum novo avanço.')
            check(step==0 and (title or video_editor(nodes)),
                  'Tela sem sinais do editor de Reels. Nenhum toque efetuado.')
            print('Instagram | editor de vídeo reconhecido. Tocando em Avançar.',flush=True)
            advance=next_buttons(nodes)
            if not advance and video_editor(nodes):
                advance=self._suggest(nodes,'avancar')
            self.tap(unique(advance,'avançar no editor'))
            nodes=self.screen('Novo reel')
        check(reel,'Formato Reel não confirmado')
        if os.getenv('VIA_DOWNLOADS')=='SIM': visual_guard(nodes)
        if live:
            check(find(nodes,REEL_TITLES) and find(nodes,EDIT_COVER) and publish_screen(nodes),
                  'Novo reel não confirmado antes da legenda.')
        field=unique(fields,'legenda')
        if not caption_matches(field,caption):
            check_empty_caption(field)
            check(TYPEABLE_CAPTION.fullmatch(caption),
                  'Instagram ignorou o texto Unicode. Teste a legenda simples sem emojis ou acentos.')
            if os.getenv('VIA_DOWNLOADS')=='SIM' or field.get('class')!='android.widget.EditText':
                # O rótulo pode abrir um editor próprio ou ativar o teclado na própria tela.
                self._type_caption(caption,original=field)
                nodes=self._after_caption(caption)
            else:
                self.tap(field)
                self.shell("input text '"+caption.replace(' ','%s')+"'")
                ime=self.shell('dumpsys input_method | grep -E "mInputShown|mIsInputViewShown" || true')
                if 'mInputShown=true' in ime or 'mIsInputViewShown=true' in ime:
                    self.shell('input keyevent 4')
                nodes=self.screen('conferência da legenda')
        elif not cover_name:
            nodes=self.screen('conferência da legenda')
        if cover_name:
            checked_caption(nodes,caption)
            print('Instagram | legenda conferida. Abrindo Editar capa.',flush=True)
            nodes=self.cover(nodes,cover_name,caption)
        button=self.button(caption,nodes)
        print('Capa | retorno a Novo reel e legenda conferidos.' if cover_name else
              'Instagram | legenda conferida.',flush=True)
        if live:
            share_target(nodes,caption)
            self.ready_caption=caption
        return button

    def _focused_tap(self,point):
        x,y=point
        result=self.shell(f'{visao.FOCUS} && input tap {x:d} {y:d} && echo MPVISOK')
        check(result=='MPVISOK','Instagram sem foco ou toque sem confirmação. Sem repetição.')

    def share_reel(self,caption,before_share):
        check(reel_authorization()==self.user and self.ready_caption==caption and caption,
              'Publicação sem prévia preparada nesta sessão.')
        self.ready_caption=None
        check(not cover_first() or self.cover_confirmed,'Capa sem confirmação nesta sessão.')
        nodes=self.screen('conferência final de Novo reel')
        try:
            point=_read_share_point(self,nodes,caption)
        except RuntimeError:
            layout_report('conferência final de Novo reel',self.last_form[1] if self.last_form else nodes)
            raise
        phase('Reserva e toque em Compartilhar')
        before_share()
        self._focused_tap(point)
        print('Instagram | Compartilhar acionado uma vez. Conferindo no perfil.',flush=True)

    def button(self,caption,nodes=None):
        if nodes is None: nodes=self.screen('conferência final')
        checked_caption(nodes,caption)
        buttons=find(nodes,SHARE_LABELS)
        if os.getenv('MODO') in PLAYER_MODES: buttons=same_control(buttons)
        return unique(buttons,'compartilhar')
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
