"""Regressões do rodapé de Novo reel. XML e serviços simulados, sem telefone."""
import os
import unittest
from unittest.mock import patch

import instagram as ig
import test_gravacao325 as video
import test_reel31 as flow
from test_tela import node


PAIR=video.DRAFT+video.SHARE
ROW=node('','share_and_draft_container','android.widget.LinearLayout','[0,640][322,706]')


def wrap(page,wrapper=ROW,children=PAIR):
    assert PAIR.encode() in page
    nested=wrapper.replace('/>','>')+children+'</node>'
    return page.replace(PAIR.encode(),nested.encode())


def extra(page,control):
    return page.replace(b'</hierarchy>',control.encode()+b'</hierarchy>')


def clickable(control):
    return control.replace('enabled="true"','clickable="true" enabled="true"')


def disabled(control):
    return control.replace('enabled="true"','enabled="false"')


def grouped(text=video.TEXT):
    return [wrap(p) if PAIR.encode() in p else p for p in video.recorded(text)]


OVERLAY=clickable(node('Texto particular','id_particular','android.widget.Button','[160,640][314,692]'))


class Preview(unittest.TestCase):
    ops=video.Preview.ops
    shell=video.Preview.shell
    run_preview=video.Preview.run_preview
    safe=video.Preview.safe

    def setUp(self):
        video.Preview.setUp(self)
        # Nenhuma prévia deve depender de preparar um gesto de publicação.
        self.enterContext(patch('instagram.share_target',side_effect=AssertionError('alvo final na prévia')))
        self.enterContext(patch.object(ig.Instagram,'button',side_effect=AssertionError('botão na prévia')))

    def test_menu_downloads_grouped_footer_and_railway_caption(self):
        menu=flow.menu
        apps=['Bluetooth','Mensagens','Quick Share']
        self.screens[3:4]=[menu.player_with_toolbar(full=True),menu.chooser(*apps,'Ver tudo'),
                           menu.chooser(*apps,'Drive','Messages','Feed','Stories'),
                           menu.player_with_toolbar('Compartilhar com Reels',full=True)]
        self.screens.extend(grouped(video.CUSTOM+' '+video.MARK))
        with patch.dict(os.environ,LEGENDA_REEL=video.CUSTOM):
            self.run_preview()
        self.assertFalse(self.screens)
        self.assertEqual(self.actions[-8:],[flow.NEXT_TAP,video.EDIT_TAP,video.ROLL_TAP,video.PHOTO_TAP,
            flow.CHECK,video.INPUT,"input text 'Quem%sfaria%sisso?%s#memes%sM37338ba501'",flow.CHECK])
        output=self.log.getvalue()
        for message in ('Iniciando sessão do PhoneGrid. Modo previa','Reels identificado ao voltar',
                        'agrupador comum','Prévia validada'):
            self.assertIn(message,output)
        self.assertNotIn(video.CUSTOM,output)
        self.assertFalse(self.uploads)
        self.safe()

    def test_footer_unavailable_while_editing_is_not_the_target(self):
        screens=grouped()
        screens[0]=wrap(video.new_reel(),disabled(ROW),video.DRAFT+disabled(video.SHARE))
        screens[4]=extra(screens[4],OVERLAY)
        self.screens.extend(screens)
        self.run_preview()
        self.assertIn('Prévia validada',self.log.getvalue())
        self.assertEqual(self.actions.count(flow.CHECK),2)
        self.safe()

    def test_persistent_obstacle_reports_only_structure_and_never_arms_share(self):
        self.screens.extend([extra(p,OVERLAY) if PAIR.encode() in p else p for p in grouped()])
        self.run_preview()
        self.assertFalse(self.screens)
        output=self.log.getvalue()
        self.assertIn('capa e legenda conferidas. Publicação bloqueada',output)
        self.assertIn('Mapa | Compartilhar',output)
        self.assertIn('sobreposto clicável',output)
        for private in ('Texto particular','id_particular','<node','Prévia validada'):
            self.assertNotIn(private,output)
        self.assertEqual(self.actions.count(flow.CHECK),2)
        self.safe()

    def test_real_conflict_at_cover_stops_before_tap(self):
        overlay=OVERLAY.replace('[160,640][314,692]','[111,275][185,311]')
        self.screens.append(extra(wrap(video.new_reel()),overlay))
        with self.assertRaisesRegex(RuntimeError,'Outra ação sobre Editar capa'):
            self.run_preview()
        self.assertNotIn(video.EDIT_TAP,self.actions)
        self.assertIn('Mapa | Novo reel',self.log.getvalue())
        self.assertIn('Mapa | Capa',self.log.getvalue())
        self.assertNotIn('Texto particular',self.log.getvalue())
        self.safe()

    def test_active_input_has_no_blind_tap(self):
        overlay=clickable(node('',bounds='[120,311][211,373]'))
        screens=grouped()[:5]
        screens[-1]=extra(screens[-1],overlay)
        self.screens.extend(screens)
        with self.assertRaisesRegex(RuntimeError,'Outro controle sobre o campo'):
            self.run_preview()
        self.assertNotIn(video.INPUT,self.actions)
        self.assertNotIn(video.campos.TYPE,self.actions)
        self.safe()

    def test_retry_check_same_screen_with_footer(self):
        self.screens.extend([wrap(video.new_reel())]*2+grouped())
        self.run_preview()
        self.assertEqual(self.actions.count(video.EDIT_TAP),2)
        self.assertEqual(self.actions.count(video.campos.TYPE),1)
        self.safe()


class Controls(unittest.TestCase):
    def test_nested_108_nodes(self):
        # Mesmo tamanho da árvore informada no log antigo. Estrutura de teste.
        original=wrap(video.new_reel())
        filler=node('',bounds='[10,440][300,480]')*(108-len(video.parse(original)))
        nodes=video.parse(extra(original,filler))
        self.assertEqual(len(nodes),108)
        self.assertEqual(ig.center(ig.blank_reel(nodes,video.TEXT)),(160,342))

    def test_android_role_suffix_and_parent_button(self):
        label=video.SHARE.replace('Compartilhar','Compartilhar, botão')
        parent=clickable(node('','clips_share_button','android.widget.Button','[165,645][315,689]'))
        pair=video.DRAFT+parent.replace('/>','>')+label+'</node>'
        nodes=video.parse(wrap(video.final(),children=pair))
        self.assertEqual(ig.share_target(nodes,video.TEXT,cover_confirmed=True),(238,667))

    def test_share_sheet_namespace_is_not_itself_an_action(self):
        edit=node('Editar capa','clips_share_sheet_edit_cover_button',bounds='[112,281][176,301]')
        page=video.new_reel().replace(video.EDIT.encode(),edit.encode())
        ig.blank_reel(video.parse(page),video.TEXT)
        with self.assertRaisesRegex(RuntimeError,'sobre Editar capa'):
            ig.blank_reel(video.parse(page.replace(b'edit_cover_button',b'share_button')),video.TEXT)

    def test_same_rectangle_without_xml_relationship_is_not_a_group(self):
        for overlay in (ROW,OVERLAY,clickable(node('',bounds='[166,650][311,689]')),
                        disabled(node('',bounds='[166,650][311,689]'))):
            with self.subTest(overlay=overlay),self.assertRaisesRegex(RuntimeError,'Compartilhar bloqueado'):
                ig.share_target(video.parse(extra(video.final(),overlay)),video.TEXT,cover_confirmed=True)

    def test_group_does_not_hide_conflicting_action(self):
        for parent in (disabled(ROW),clickable(ROW),ROW.replace('share_and_draft_container','delete_button'),
                       ROW.replace('text=""','text="Descartar"')):
            with self.subTest(parent=parent),self.assertRaisesRegex(RuntimeError,'Compartilhar bloqueado'):
                ig.share_target(video.parse(wrap(video.final(),parent)),video.TEXT,cover_confirmed=True)

    def test_disabled_final_button_is_never_live(self):
        page=wrap(video.final(),children=video.DRAFT+disabled(video.SHARE))
        with self.assertRaisesRegex(RuntimeError,'Compartilhar bloqueado'):
            ig.share_target(video.parse(page),video.TEXT,cover_confirmed=True)

    def test_hint_is_not_a_share_label(self):
        page=video.final().replace(b'text="Compartilhar"',b'text="" hint="Compartilhar"')
        with self.assertRaisesRegex(RuntimeError,'Compartilhar em Novo reel'):
            ig.share_target(video.parse(page),video.TEXT,cover_confirmed=True)

    def test_caption_with_action_id_is_rejected(self):
        page=video.new_reel().replace(b'resource-id="caption"',b'resource-id="share_button"')
        with self.assertRaises(RuntimeError): ig.blank_reel(video.parse(page),video.TEXT)


class PublicationSimulated(unittest.TestCase):
    ops=video.PublicacaoSimulada.ops
    shell=video.PublicacaoSimulada.shell
    post=video.PublicacaoSimulada.post
    setUp=video.PublicacaoSimulada.setUp

    def test_grouped_footer_share_once_with_new_read_and_db(self):
        self.screens.extend(grouped()+[wrap(video.final()),flow.NAV,flow.PROFILE,flow.POST_GRID,flow.POST])
        self.post()
        self.assertFalse(self.screens)
        self.assertEqual(self.actions.count(flow.SHARE),1)
        self.assertEqual(self.before,[('incerto',)])
        self.assertEqual(self.db.execute('SELECT estado FROM fila').fetchone(),('confirmado',))

    def test_new_overlay_at_final_read_aborts_before_db_or_tap(self):
        self.screens.extend(grouped()+[extra(wrap(video.final()),OVERLAY)])
        with self.assertRaisesRegex(RuntimeError,'Compartilhar bloqueado'):
            self.post()
        self.assertNotIn(flow.SHARE,self.actions)
        self.assertFalse(self.before)
        self.assertIn('Mapa | conferência final',self.log.getvalue())
        self.assertNotIn('Texto particular',self.log.getvalue())
        self.assertNotIn(video.TEXT,self.log.getvalue())

    def test_persistent_conflict_not_live(self):
        steps=grouped()
        steps[-1]=extra(steps[-1],OVERLAY)
        self.screens.extend(steps)
        with self.assertRaisesRegex(RuntimeError,'Compartilhar bloqueado'):
            self.post()
        self.assertEqual(self.actions.count(flow.CHECK),2)
        self.assertNotIn(flow.SHARE,self.actions)
        self.assertFalse(self.before)
