"""Reconstrução do mapa de 108 elementos da V3.2.8. Sem rede.

Caixas e relações vêm do log. IDs, classes e nós não registrados são
hipóteses de teste. Todas as coordenadas fixas ficam neste simulador.
"""
import base64
import contextlib
import gzip
import io
import os
import re
import unittest
from unittest.mock import patch

import instagram as ig
import test_gravacao325 as video
import test_reel31 as flow
import test_visto328 as ui
from test_rodape327 import clickable,disabled,extra
from test_tela import node,xml
from test_visto328 import group


ROW=clickable(node('','clips_share_sheet_save_draft_and_share_container',
                   'android.widget.LinearLayout','[0,2076][1080,2254]'))
DRAFT=clickable(node('Salvar rascunho','save_draft_button','android.widget.Button','[42,2105][519,2221]'))
SHARE=clickable(node('Compartilhar','share_button','android.widget.Button','[561,2105][1038,2221]'))
LEFT=node('Salvar rascunho',bounds='[139,2139][422,2186]')
RIGHT=node('Compartilhar',bounds='[683,2139][915,2186]')
POST_TAP='input tap 799 2162'
CLIPPED=clickable(node('Editar capa',bounds='[378,0][594,121]'))
SETTINGS=node('Marcar pessoas',bounds='[42,680][1038,804]')+node('Adicionar localização',bounds='[42,810][1038,926]')


def footer(row=ROW,draft=DRAFT,share=SHARE):
    return group(row,group(draft,LEFT),group(share,RIGHT))


def caption_page(value=video.TEXT,*,active=True,buttons=None,tick=ui.TICK,clipped=True,overlay=''):
    field=clickable(node(value,'caption','android.widget.EditText','[42,210][1038,336]'))
    if active: field=field.replace('/>',' focused="true"/>')
    tools=group(node('','caption_tools',bounds='[0,336][1080,487]'),
                group(clickable(node('',bounds='[423,357][640,457]')),
                      node('',bounds='[455,388][618,434]'),node('',bounds='[476,393][614,424]')))
    layer=node('',bounds='[0,210][1080,487]')
    editor=group(clickable(layer),group(layer,group(layer,field,tools)))
    cover=group(clickable(node('',bounds='[0,0][909,140]')),CLIPPED) if clipped else ''
    bar=ui.header('Novo reel',tick=tick) if active else node('Novo reel',bounds=ui.TITLE_BOX)
    content=(cover+editor+SETTINGS+(footer() if buttons is None else buttons)
             +node('Prévia',bounds='[310,10][545,100]')+node('',bounds='[0,0][1080,208]')+bar+overlay)
    filler=node('',bounds='[34,1320][292,1424]')*(107-content.count('<node '))
    return xml(group(ui.ROOT,content,filler))


def final(text=video.TEXT,**options):
    return caption_page(text,active=False,**options)


def path(text=video.TEXT):
    return ui.path(text)[:5]+[caption_page(video.HINT),caption_page(text),final(text)]


class Controls(unittest.TestCase):
    def setUp(self):
        self.log=self.enterContext(contextlib.redirect_stdout(io.StringIO()))

    def test_map_v328(self):
        nodes=video.parse(caption_page())
        ig.layout_report('visto da legenda',nodes)
        lines=[
            'visto da legenda | elementos 108',
            'Capa (378, 0, 594, 121) | ativo 1 | clicável 1 | outros 3 pai clicável, sobreposto com rótulo, sobreposto',
            'Legenda (42, 210, 1038, 336) | ativo 1 | clicável 1 | outros 3 pai clicável, pai, pai',
            'Legenda (0, 336, 1080, 487) | ativo 1 | clicável 0 | outros 6 pai clicável, pai, pai, filho clicável, filho',
            'Rascunho (42, 2105, 519, 2221) | ativo 1 | clicável 1 | outros 2 pai clicável id de ação, filho com rótulo',
            'Rascunho (139, 2139, 422, 2186) | ativo 1 | clicável 0 | outros 2 pai clicável id de ação, pai clicável com rótulo id de ação',
            'Compartilhar (561, 2105, 1038, 2221) | ativo 1 | clicável 1 | outros 2 pai clicável id de ação, filho com rótulo',
            'Compartilhar (683, 2139, 915, 2186) | ativo 1 | clicável 0 | outros 2 pai clicável id de ação, pai clicável com rótulo id de ação',
            'Visto (922, 73, 1048, 199) | ativo 1 | clicável 1 | outros 4 sobreposto, sobreposto, pai clicável, pai']
        self.assertEqual(self.log.getvalue().splitlines(),['Mapa | '+line for line in lines])
        target=ig.caption_done(nodes,video.TEXT,allow_inline=True)
        self.assertEqual(ig.center(target),(985,136))

    def test_grouped_footer_after_tick(self):
        self.assertEqual(ig.share_target(video.parse(final()),video.TEXT,cover_confirmed=True),(799,2162))

    def test_field_without_cover_or_with_description_only(self):
        page=caption_page(clipped=False).replace(('text="'+video.TEXT+'"').encode(),
                        ('text="" content-desc="'+video.TEXT+'"').encode())
        self.assertEqual(ig.center(ig.caption_done(video.parse(page),video.TEXT,allow_inline=True)),(985,136))

    def test_full_form_needs_scoped_inline_and_positive_confirmation(self):
        with self.assertRaises(RuntimeError): ig.caption_done(video.parse(caption_page()),video.TEXT)
        for page in (caption_page(buttons=SHARE),caption_page(buttons=DRAFT),final(),
                     caption_page(tick=ui.TICK.replace('Concluir','').replace('action_bar_button_done','')),
                     caption_page(tick=disabled(ui.TICK)),caption_page(tick=ui.TICK.replace('Concluir','Enviar')),
                     caption_page(overlay=clickable(node('Excluir',bounds=ui.CHECK_BOX))),
                     caption_page(overlay=node('Recentes')),caption_page(overlay=node('Avançar')),
                     caption_page(overlay=node('Adicionar do rolo da câmera')),
                     caption_page().replace(b'android.widget.EditText',b'android.widget.TextView'),
                     caption_page().replace(b'[42,210][1038,336]',b'[42,2105][1038,2221]'),
                     caption_page().replace(b'caption"',b'search_input"')):
            with self.subTest(page=page[:60]),self.assertRaises(RuntimeError):
                ig.caption_done(video.parse(page),video.TEXT,allow_inline=True)

    def test_no_share_while_editing(self):
        with self.assertRaisesRegex(RuntimeError,'ainda visível'):
            ig.share_target(video.parse(caption_page()),video.TEXT,cover_confirmed=True)

    def test_only_real_pair_with_separate_actions(self):
        invalid=[footer(row=disabled(ROW)),footer(row=ROW.replace('text=""','text="Outra ação"')),
                 footer(row=ROW.replace('save_draft_and_share_container','delete_container')),
                 footer(draft=disabled(DRAFT)),footer(share=disabled(SHARE)),
                 footer(draft=DRAFT.replace('clickable="true"','clickable="false"')),
                 footer(share=SHARE.replace('clickable="true"','clickable="false"')),
                 footer(share=SHARE.replace('561,2105','480,2105')),
                 footer().replace(RIGHT,'')+RIGHT,
                 footer(share=SHARE.replace('share_button','delete_button')),
                 footer().replace(LEFT,LEFT+clickable(node('',bounds='[30,2130][80,2173]')))]
        for variant in invalid:
            with self.subTest(footer=variant[:160]),self.assertRaises(RuntimeError):
                ig.share_target(video.parse(final(buttons=variant)),video.TEXT,cover_confirmed=True)

    def test_real_sibling_over_share(self):
        page=extra(final(),clickable(node('',bounds='[561,2105][1038,2221]')))
        with self.assertRaisesRegex(RuntimeError,'Outro controle clicável'):
            ig.share_target(video.parse(page),video.TEXT,cover_confirmed=True)


def transport(case,cmd,otherwise):
    # Simule inclusive o retorno da árvore em mais de um bloco.
    if 'uiautomator dump' in cmd and case.screens and b'caption_tools' in case.screens[0]:
        case.compressed=gzip.compress(case.screens.pop(0))
        index=0
    elif 'dd if=' in cmd and 'skip=' in cmd and 'MPUI:' in cmd:
        index=int(re.search(r'skip=(\d+)',cmd)[1])
    else:
        return otherwise(case,cmd)
    data=case.compressed
    chunk=data[index*ig.BLOCK:(index+1)*ig.BLOCK]
    return f'MPUI:G:{len(data)}:{index}:\n'+base64.encodebytes(chunk).decode()+':MPEND'


class Preview(unittest.TestCase):
    setUp=video.Preview.setUp
    ops=video.Preview.ops
    run_preview=video.Preview.run_preview
    safe=video.Preview.safe

    def shell(self,cmd):
        return transport(self,cmd,video.Preview.shell)

    def test_railway(self):
        ui.menu_path(self.screens)
        self.screens.extend(path(video.CUSTOM+' '+video.MARK))
        with patch.dict(os.environ,LEGENDA_REEL=video.CUSTOM):
            self.run_preview()
        self.assertIn('Prévia validada',self.log.getvalue())
        self.assertFalse(self.screens)
        self.assertFalse(self.uploads)
        self.assertEqual(self.actions.count(ui.CHECK_TAP),2)
        self.assertEqual(sum(c.startswith('input text ') for c in self.actions),1)
        self.assertNotIn(video.CUSTOM,self.log.getvalue())
        self.assertNotIn(POST_TAP,self.actions)
        self.safe()

    def test_delayed_transition_even_with_footer(self):
        self.screens.extend(path()[:-1]+[caption_page(),final(clipped=False)])
        self.run_preview()
        self.assertIn('Prévia validada',self.log.getvalue())
        self.assertEqual(self.actions.count(ui.CHECK_TAP),2)
        self.assertEqual(self.actions.count(video.campos.TYPE),1)
        self.assertNotIn(POST_TAP,self.actions)
        self.safe()

    def test_wrong_text_stops_before_second_tick(self):
        self.screens.extend(path()[:6]+[caption_page('texto incompleto')])
        with self.assertRaises(RuntimeError): self.run_preview()
        self.assertNotIn('texto incompleto',self.log.getvalue())
        self.assertEqual(self.actions.count(ui.CHECK_TAP),1)
        self.assertEqual(self.actions.count(video.campos.TYPE),1)
        self.assertNotIn(POST_TAP,self.actions)
        self.safe()

    def test_blocked_post_is_only_a_preview_warning(self):
        other=clickable(node('Cancelar',bounds='[561,2105][1038,2221]'))
        self.screens.extend(path()[:-1]+[extra(final(),other)])
        self.run_preview()
        self.assertIn('Publicação bloqueada',self.log.getvalue())
        self.assertNotIn('Prévia validada',self.log.getvalue())
        self.assertNotIn(POST_TAP,self.actions)
        self.safe()


class Simulation(unittest.TestCase):
    setUp=video.PublicacaoSimulada.setUp
    ops=video.PublicacaoSimulada.ops
    post=video.PublicacaoSimulada.post

    def shell(self,cmd):
        if POST_TAP in cmd:
            self.before.append(self.db.execute('SELECT estado FROM fila').fetchone())
            if self.lost: raise TimeoutError('simulação')
        return transport(self,cmd,video.PublicacaoSimulada.shell)

    def test_authorized_once_after_final_read_only(self):
        self.screens.extend(path()+[final(),flow.NAV,flow.PROFILE,flow.POST_GRID,flow.POST])
        self.post()
        self.assertEqual(self.before,[('incerto',)])
        self.assertEqual(self.actions.count(ui.CHECK_TAP),2)
        self.assertEqual(self.actions.count(POST_TAP),1)
        self.assertEqual(self.db.execute('SELECT estado FROM fila').fetchone(),('confirmado',))
        self.assertFalse(self.screens)

    def test_visible_tick_never_arms_publication(self):
        self.screens.extend(path()[:-1]+[caption_page(),caption_page()])
        with self.assertRaisesRegex(RuntimeError,'ainda visível'): self.post()
        self.assertEqual(self.actions.count(ui.CHECK_TAP),2)
        self.assertEqual(self.actions.count(video.campos.TYPE),1)
        self.assertFalse(self.before)
        self.assertNotIn(POST_TAP,self.actions)

    def test_caption_changed_on_fresh_read(self):
        self.screens.extend(path()+[final('alterada')])
        with self.assertRaises(RuntimeError): self.post()
        self.assertFalse(self.before)
        self.assertNotIn(POST_TAP,self.actions)

    def test_overlay_on_fresh_read_stops_before_db(self):
        self.screens.extend(path()+[final(overlay=clickable(node('',bounds='[561,2105][1038,2221]')))])
        with self.assertRaisesRegex(RuntimeError,'Compartilhar bloqueado'): self.post()
        self.assertFalse(self.before)
        self.assertNotIn(POST_TAP,self.actions)

    def test_lost_response_leaves_one_uncertain_record(self):
        self.screens.extend(path()+[final()])
        self.lost=True
        with self.assertRaises(TimeoutError): self.post()
        self.post()
        self.assertEqual(self.before,[('incerto',)])
        self.assertEqual(self.db.execute('SELECT estado FROM fila').fetchall(),[('incerto',)])
