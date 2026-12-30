"""Mapa da V3.2.7 reconstruído com caixas e relações observadas. Sem rede.

O XML não veio no log. Classes, ids, dimensões não exibidas e conteúdo
dos demais nós são sintéticos. As coordenadas aqui são dados de teste.
"""
import contextlib
import io
import os
import unittest
from unittest.mock import patch

import instagram as ig
import test_gravacao325 as video
import test_reel31 as flow
from test_tela import node,xml
from test_rodape327 import clickable,disabled


CHECK_BOX='[922,73][1048,199]'
TITLE_BOX='[190,104][480,167]'
BAR_BOX='[0,64][1080,208]'
TICK=clickable(node('Concluir','action_bar_button_done','android.widget.ImageButton',CHECK_BOX))
BAR=clickable(node('','action_bar','android.widget.FrameLayout',BAR_BOX))
SIBLING=node('','','android.view.View',BAR_BOX)
WRAP=node('','','android.widget.FrameLayout',CHECK_BOX)
ROOT=node('','','android.widget.FrameLayout','[0,0][1080,2340]')
EDIT=clickable(node('Editar capa',bounds='[378,810][594,936]'))
CROP=node('Cortar imagem do perfil',bounds='[300,580][782,654]')
ROLL_TEXT='Adicionar do rolo da câmera'
ROLL=clickable(node(ROLL_TEXT,bounds='[42,2126][1038,2242]'))
LABEL=node(ROLL_TEXT,bounds='[296,2160][783,2207]')
CHECK_TAP='input tap 985 136'
EDIT_TAP='input tap 486 873'


def group(parent,*children):
    return parent.replace('/>','>')+''.join(children)+'</node>'


def header(title,*,tick=TICK,bar=BAR,sibling=SIBLING,wrap=WRAP):
    return sibling+group(bar,node(title,bounds=TITLE_BOX),group(wrap,tick))


def cover(**options):
    body=group(ROLL,LABEL)+CROP+header('Editar capa',**options)
    filler=node('',bounds='[30,1510][106,1624]')*(44-body.count('<node '))
    return xml(group(ROOT,body,filler))


def entry(value=video.TEXT,**options):
    field=node(value,'caption','android.widget.EditText','[32,312][1048,558]')
    return xml(group(ROOT,header('Novo reel',**options),field.replace('/>',' focused="true"/>')))


def form():
    return xml(group(ROOT,node('Novo reel',bounds=TITLE_BOX),EDIT,
        node(video.HINT,'caption',bounds='[36,1040][1044,1190]'),
        node('Salvar rascunho',bounds='[36,2078][525,2192]'),
        node('Compartilhar',bounds='[555,2078][1044,2192]')))


def path(text=video.TEXT):
    return [form(),cover(),video.PICKER,cover(),form(),entry(video.HINT),entry(text),video.final(text)]


def menu_path(screens):
    menu=flow.menu
    apps=['Bluetooth','Mensagens','Quick Share']
    screens[3:4]=[menu.player_with_toolbar(full=True),menu.chooser(*apps,'Ver tudo'),
                  menu.chooser(*apps,'Drive','Messages','Feed','Stories'),
                  menu.player_with_toolbar('Compartilhar com Reels',full=True)]


class Controls(unittest.TestCase):
    def setUp(self):
        self.log=self.enterContext(contextlib.redirect_stdout(io.StringIO()))

    def test_map_from_v327(self):
        nodes=video.parse(cover())
        ig.layout_report('seleção da capa',nodes)
        for line in ('Mapa | seleção da capa | elementos 45',
                     'Mapa | Rolo (42, 2126, 1038, 2242) | ativo 1 | clicável 1 | outros 1 filho com rótulo',
                     'Mapa | Rolo (296, 2160, 783, 2207) | ativo 1 | clicável 0 | outros 1 pai clicável com rótulo',
                     'Mapa | Capa (190, 104, 480, 167) | ativo 1 | clicável 0 | outros 2 sobreposto, pai clicável',
                     'Mapa | Visto (922, 73, 1048, 199) | ativo 1 | clicável 1 | outros 3 sobreposto, pai clicável, pai'):
            self.assertIn(line,self.log.getvalue())
        self.assertEqual(ig.center(ig.top_confirmation(nodes,ig.EDIT_COVER,'Capa')),(985,136))

    def test_caption_same_toolbar(self):
        nodes=video.parse(entry())
        self.assertEqual(ig.center(ig.caption_done(nodes,video.TEXT,allow_inline=True)),(985,136))

    def test_id_only_or_label_only(self):
        for tick in (TICK.replace('Concluir',''),TICK.replace('action_bar_button_done',''),
                     TICK.replace('Concluir','Concluído, botão')):
            with self.subTest(tick=tick):
                target=ig.top_confirmation(video.parse(cover(tick=tick)),ig.EDIT_COVER,'Capa')
                self.assertEqual(ig.center(target),(985,136))

    def test_nested_caption_inside_tick(self):
        tick=group(TICK,node('Concluir',bounds='[949,99][1021,173]'))
        target=ig.top_confirmation(video.parse(cover(tick=tick)),ig.EDIT_COVER,'Capa')
        self.assertEqual(ig.center(target),(985,136))

    def test_changed_resolution(self):
        import re
        moved=re.sub(rb'\d+',lambda m:str(int(m[0])*2).encode(),cover().split(b'<hierarchy')[1])
        nodes=video.parse(b'<hierarchy'+moved)
        self.assertEqual(ig.center(ig.top_confirmation(nodes,ig.EDIT_COVER,'Capa')),(1970,272))

    def test_independent_clickable_even_on_same_bounds(self):
        for sibling in (TICK,clickable(SIBLING),clickable(WRAP),
                        clickable(node('Excluir','delete_button',bounds=CHECK_BOX))):
            with self.subTest(sibling=sibling),self.assertRaises(RuntimeError):
                ig.top_confirmation(video.parse(cover(sibling=sibling)),ig.EDIT_COVER,'Capa')

    def test_no_exception_for_unsafe_bar_or_target(self):
        for changes in ({'bar':disabled(BAR)},{'bar':BAR.replace('action_bar','share_button')},
                        {'bar':BAR.replace('action_bar','action_bar_button_back')},
                        {'bar':BAR.replace('text=""','text="Excluir"')},
                        {'bar':BAR.replace('FrameLayout','Button')},
                        {'wrap':disabled(WRAP)},{'tick':disabled(TICK)},
                        {'tick':TICK.replace('action_bar_button_done','publish_button')},
                        {'tick':TICK.replace('Concluir','Cancelar')},
                        {'tick':TICK.replace('Concluir','').replace('action_bar_button_done','')},
                        {'tick':TICK.replace('clickable="true"','clickable="false"')}):
            with self.subTest(changes=changes),self.assertRaises(RuntimeError):
                ig.top_confirmation(video.parse(cover(**changes)),ig.EDIT_COVER,'Capa')

    def test_two_different_parents_are_not_one_toolbar(self):
        page=xml(group(ROOT,group(BAR,node('Editar capa',bounds=TITLE_BOX)),
                       group(BAR.replace(BAR_BOX,'[520,64][1080,208]'),TICK),CROP))
        with self.assertRaises(RuntimeError):
            ig.top_confirmation(video.parse(page),ig.EDIT_COVER,'Capa')

    def test_still_requires_caption_to_match(self):
        with self.assertRaisesRegex(RuntimeError,'legenda digitada|Texto divergente'):
            ig.caption_done(video.parse(entry('outra')),video.TEXT,allow_inline=True)


class Preview(unittest.TestCase):
    setUp=video.Preview.setUp
    ops=video.Preview.ops
    shell=video.Preview.shell
    run_preview=video.Preview.run_preview
    safe=video.Preview.safe

    def test_menu_cover_then_caption(self):
        menu_path(self.screens)
        self.screens.extend(path(video.CUSTOM+' '+video.MARK))
        with patch.dict(os.environ,LEGENDA_REEL=video.CUSTOM):
            self.run_preview()
        self.assertEqual(self.actions[-8:],[flow.NEXT_TAP,EDIT_TAP,'input tap 539 2183',
            video.PHOTO_TAP,CHECK_TAP,'input tap 540 1115',
            "input text 'Quem%sfaria%sisso?%s#memes%sM37338ba501'",CHECK_TAP])
        self.assertIn('Prévia validada',self.log.getvalue())
        self.assertFalse(self.screens)
        self.assertFalse(self.uploads)
        self.assertNotIn(video.CUSTOM,self.log.getvalue())
        self.safe()

    def test_transition_does_not_repeat_either_tick(self):
        steps=path()
        self.screens.extend(steps[:4]+[cover()]+steps[4:7]+[entry(),steps[-1]])
        self.run_preview()
        self.assertEqual(self.actions.count(CHECK_TAP),2)
        self.assertEqual(self.actions.count(video.campos.TYPE),1)
        self.assertIn('Prévia validada',self.log.getvalue())
        self.safe()

    def test_overlay_stops_cover_without_leaking_content(self):
        other=clickable(node('Informação privada','id_privado',bounds=CHECK_BOX))
        self.screens.extend(path()[:3]+[cover(sibling=other)])
        with self.assertRaisesRegex(RuntimeError,'incompatível sobre o visto'):
            self.run_preview()
        self.assertNotIn(CHECK_TAP,self.actions)
        self.assertNotIn(video.campos.TYPE,self.actions)
        self.assertIn('visto bloqueado | rótulo de outra ação | sobreposto',self.log.getvalue())
        self.assertNotIn('Informação privada',self.log.getvalue())
        self.assertNotIn('id_privado',self.log.getvalue())
        self.safe()

    def test_overlay_on_caption_does_not_repeat_input(self):
        self.screens.extend(path()[:6]+[entry(sibling=clickable(SIBLING))])
        with self.assertRaisesRegex(RuntimeError,'Legenda .*incompatível sobre o visto'):
            self.run_preview()
        self.assertEqual(self.actions.count(CHECK_TAP),1)
        self.assertEqual(self.actions.count(video.campos.TYPE),1)
        self.safe()


class Simulation(unittest.TestCase):
    setUp=video.PublicacaoSimulada.setUp
    ops=video.PublicacaoSimulada.ops
    shell=video.PublicacaoSimulada.shell
    post=video.PublicacaoSimulada.post

    def test_single_share_only_after_two_checks_in_authorized_simulation(self):
        self.screens.extend(path()+[video.final(),flow.NAV,flow.PROFILE,flow.POST_GRID,flow.POST])
        self.post()
        self.assertEqual(self.actions.count(CHECK_TAP),2)
        self.assertEqual(self.actions.count(flow.SHARE),1)
        self.assertEqual(self.before,[('incerto',)])
        self.assertEqual(self.db.execute('SELECT estado FROM fila').fetchone(),('confirmado',))
        self.assertFalse(self.screens)

    def test_toolbar_rule_does_not_apply_to_footer(self):
        pair=video.DRAFT+video.SHARE
        parent=clickable(node('',klass='android.widget.FrameLayout',bounds='[0,640][322,701]'))
        final=video.final().replace(pair.encode(),group(parent,pair).encode())
        self.screens.extend(path()+[final])
        with self.assertRaisesRegex(RuntimeError,'Compartilhar bloqueado'):
            self.post()
        self.assertNotIn(flow.SHARE,self.actions)
        self.assertFalse(self.before)
