import base64
"""Adaptador experimental para a interface Android em português ou inglês."""
import time, re, os
import xml.etree.ElementTree as ET
from services import check, is_video_document

APP='com.instagram.android'

def label(n):
    return [n.get(k,'').strip().casefold() for k in ('text','content-desc')]

def find(nodes,words,ids=()):
    return [n for n in nodes if n.get('enabled')=='true' and
            (set(label(n)) & set(words) or n.get('resource-id','').split('/')[-1] in ids)]

def unique(nodes,step):
    check(len(nodes)==1,'Revise a tela de '+step+' (alvos encontrados '+str(len(nodes))+')')
    return nodes[0]

class Instagram:
    def __init__(self,phone,user):
        self.shell=phone.shell
        self.user=user
    def screen(self):
        time.sleep(3)
        raw=self.shell('uiautomator dump /data/local/tmp/meme.xml >/dev/null && cat /data/local/tmp/meme.xml && rm /data/local/tmp/meme.xml')
        root=ET.fromstring(raw)
        nodes=[n for n in root.iter('node') if n.get('package')==APP]
        check(nodes,'Instagram não está visível')
        return nodes
    def tap(self,node):
        b=list(map(int,re.findall(r'-?\d+',node.get('bounds',''))))
        check(len(b)==4 and 0<=b[0]<b[2] and 0<=b[1]<b[3],'Botão fora da tela')
        self.shell(f'input tap {(b[0]+b[2])//2} {(b[1]+b[3])//2}')
    def profile(self):
        self.shell('monkey -p '+APP+' -c android.intent.category.LAUNCHER 1')
        nodes=self.screen()
        self.tap(unique(find(nodes,['perfil','profile','seu perfil','your profile'],['profile_tab']),'aba de perfil'))
        nodes=self.screen()
        check(find(nodes,['editar perfil','edit profile']),'Perfil próprio não confirmado')
        title=unique(find(nodes,[],['action_bar_title','action_bar_title_text','profile_header_username','action_bar_title_username']),'usuário')
        check(self.user in label(title) or '@'+self.user in label(title),'Conta divergente')
        return nodes
    def cover(self,nodes,name):
        def choose(screen,words,step):
            self.tap(unique(find(screen,words),step))
            return self.screen()
        nodes=choose(nodes,['editar capa','edit cover','capa','cover'],'editar capa')
        nodes=choose(nodes,['adicionar da galeria','adicionar do rolo da câmera','add from camera roll','add from gallery'],'galeria da capa')
        targets=[n for n in nodes if any(name in t for t in label(n))]
        self.tap(unique(targets,'nome da capa na galeria'))
        nodes=self.screen()
        for _ in range(2):
            if any(n.get('class')=='android.widget.EditText' for n in nodes): return nodes
            nodes=choose(nodes,['concluir','concluído','pronto','done'],'concluir capa')
        return nodes
    def prepare(self,uri,caption,cover_name=None):
        if is_video_document(uri):
            check(os.getenv('MODO')=='previa' and not cover_name,'Documento permitido só em prévia sem capa')
        else:
            check(re.fullmatch(r'content://media/external(?:_primary)?/video/media/\d+',uri),'Vídeo inválido')
        self.profile()
        encoded=base64.b64encode(caption.encode()).decode()
        extra=' --es android.intent.extra.TEXT "$(echo '+encoded+' | base64 -d)"'
        result=self.shell('am start -a android.intent.action.SEND -t video/mp4 --eu android.intent.extra.STREAM '+uri+' --grant-read-uri-permission -p '+APP+extra+' 2>&1')
        check(not re.search(r'exception|permission denial|error:|error type',result,re.I),
              'O Android recusou a abertura do vídeo no Instagram.')
        reel=False
        for _ in range(6):
            nodes=self.screen()
            reel=reel or bool(find(nodes,['novo reel','new reel','novo vídeo do reels','new reels','editar reel','edit reel']))
            fields=[n for n in nodes if n.get('class')=='android.widget.EditText' and
                    ('caption' in n.get('resource-id','') or any('legenda' in t or 'caption' in t for t in label(n)))]
            if fields:
                check(reel,'Formato Reel não confirmado')
                if cover_name:
                    nodes=self.cover(nodes,cover_name)
                    fields=[n for n in nodes if n.get('class')=='android.widget.EditText' and
                            ('caption' in n.get('resource-id','') or any('legenda' in t or 'caption' in t for t in label(n)))]
                field=unique(fields,'legenda')
                if field.get('text')==caption: break
                check(field.get('text','').casefold() in ('','legenda','caption') or field.get('showing-hint')=='true','Verifique texto pré-existente na legenda')
                check(re.fullmatch(r'[a-zA-Z0-9 ._#!?,_-]+',caption),'Instagram ignorou o texto Unicode. Teste a legenda simples sem emojis ou acentos.')
                self.tap(field)
                self.shell("input text '"+caption.replace(' ','%s')+"'")
                if 'mInputShown=true' in self.shell('dumpsys input_method | grep mInputShown || true'):
                    self.shell('input keyevent 4')
                break
            choices=find(nodes,['reel','reels','criar reel','create reel'])
            if choices:
                self.tap(unique(choices,'formato Reel'))
                reel=True
            else:
                self.tap(unique(find(nodes,['avançar','next']),'avançar'))
        else: raise RuntimeError('Editor não reconhecido')
        return self.button(caption)
    def button(self,caption):
        nodes=self.screen()
        check(any(n.get('class')=='android.widget.EditText' and n.get('text')==caption for n in nodes),'Legenda divergente')
        return unique(find(nodes,['compartilhar','share','compartilhar reel','share reel']),'compartilhar')
    def confirm(self,marker):
        # Nunca confirme pela prévia ou pelo simples toque em Compartilhar.
        time.sleep(30)
        nodes=self.profile()
        tab=unique(find(nodes,['reels','aba reels','reels tab'],['reels_tab','clips_tab']),'aba Reels')
        self.tap(tab)
        nodes=self.screen()
        cells=[n for n in nodes if n.get('resource-id','').split('/')[-1] in
               ('clips_grid_item_image','clips_grid_item','media_grid_item_thumbnail','image_button') and n.get('clickable')=='true']
        check(cells,'Grade não reconhecida')
        self.tap(cells[0])
        nodes=self.screen()
        more=find(nodes,['mais','more','ver mais','see more','… mais','… more'])
        if len(more)==1 and 'caption' in more[0].get('resource-id',''):
            self.tap(more[0])
            nodes=self.screen()
        check(any(self.user in label(n) or '@'+self.user in label(n) for n in nodes),'Autor não confirmado')
        check(any(marker in n.get('text','').split() and 'caption' in n.get('resource-id','')
                  and n.get('class')!='android.widget.EditText' for n in nodes),'Reel sem confirmação. Confira o perfil')
