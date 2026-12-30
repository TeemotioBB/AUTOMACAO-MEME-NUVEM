"""Caminho dos prints. Somente simulações, sem tráfego de rede ou publicação."""
import os
import unittest
from unittest.mock import patch
from urllib.error import HTTPError, URLError
import main
import instagram
import test_visao as base
import test_menu as menu
import visao
from test_capa import HINT, TEXT, EDITOR, COVER, PICKER, summary, EDIT, ROLL
from test_downloads import LIST
from test_conexao import DOC
from test_player import SHORTCUT, FAVORITE
from test_reels import NAV, PROFILE, NEXT_TAP
from test_tela import node, xml

SHARE='input tap 238 667'
CHECK='input tap 293 77'
POST_GRID=xml(node('Reel','clips_grid_item',bounds='[0,120][110,310]').replace(
    'enabled="true"','enabled="true" clickable="true"'))
POST=xml(node('@teste'),node(TEXT,'caption_text'))
NESTED=node('Avançar',klass='android.widget.TextView',bounds='[249,671][295,689]')
DUP=EDITOR.replace(b'</hierarchy>',NESTED.encode()+b'</hierarchy>')
DAY='2026-12-28'
MODE='publicar_reel'


class ReelFlowTests(unittest.TestCase):
    preview=base.VisionIntegrationTests.preview
    ops=base.VisionIntegrationTests.ops

    def setUp(self):
        base.VisionIntegrationTests.setUp(self)
        self.enterContext(patch.dict(os.environ,TESTE_ID='reel-v31-01',LEGENDA_REEL=''))
        self.before=[]
        self.lost=False

    def shell(self,cmd):
        if SHARE in cmd:
            self.before.append(self.db.execute('SELECT estado FROM fila').fetchone())
            if self.lost: raise TimeoutError('sem resposta')
        return base.VisionIntegrationTests.shell(self,cmd)

    def live(self):
        self.enterContext(patch.dict(os.environ,MODO=MODE,AUTORIZAR='PUBLICAR @teste'))

    def post(self):
        main.run(self.db,self.drive,self.phone,MODE,DAY)

    def setup_steps(self,editor=DUP):
        self.screens += [LIST,SHORTCUT,editor,summary(HINT),summary(),COVER,PICKER,COVER,summary()]

    def confirmation(self,post=POST):
        self.screens += [summary(),NAV,PROFILE,POST_GRID,post]

    def test_actual_previous_trace_duplicated_advance_preview(self):
        apps=['Bluetooth','Mensagens','Quick Share']
        self.screens.extend([LIST,menu.player_with_toolbar(full=True),menu.chooser(*apps,'Ver tudo'),
                             menu.chooser(*apps,'Drive','Messages','Feed','Stories'),
                             menu.player_with_toolbar('Compartilhar com Reels',full=True),
                             DUP,summary(HINT),summary(),COVER,PICKER,COVER,summary()])
        self.preview()
        self.assertEqual(self.actions.count(NEXT_TAP),1)
        self.assertEqual(self.actions.count(CHECK),1)
        self.assertNotIn('input tap 49 683',self.actions)
        self.assertIn('controles distintos 1',self.log.getvalue())
        self.model.assert_not_called()
        self.download.assert_not_called()

    def test_full_publish_once_after_correct_profile_content_caption_tick_and_confirmation(self):
        self.live()
        self.assertTrue(main.reserve(self.db,MODE))
        self.setup_steps()
        self.confirmation()
        self.post()
        self.assertEqual(self.actions[2:12],[FAVORITE,NEXT_TAP,'input tap 160 342',
            "input text 'Teste%sde%slegenda%sM37338ba501'",'input keyevent 4','input tap 144 291',
            'input tap 160 677','input tap 52 191',CHECK,SHARE])
        self.assertEqual(self.before,[('incerto',)])
        self.assertEqual(self.db.execute('SELECT estado FROM fila').fetchone(),('confirmado',))
        self.assertFalse(main.reserve(self.db,MODE))
        self.post()
        self.assertEqual(self.actions.count(SHARE),1)
        self.assertIn('Desligamento confirmado',self.log.getvalue())
        self.drive.archive.assert_not_called()
        self.drive.download.assert_not_called()
        self.model.assert_not_called()
        self.download.assert_not_called()

    def test_use_custom_caption_for_blank_description_no_vision(self):
        self.live()
        self.drive.videos.return_value[0]['description']=''
        self.setup_steps()
        self.confirmation()
        with patch.dict(os.environ,LEGENDA_REEL='Teste de legenda',IA_VISAO='NAO',OPENAI_API_KEY=''):
            self.post()
        self.assertEqual(self.actions.count(SHARE),1)
        self.assertIn("input text 'Teste%sde%slegenda%sM37338ba501'",self.actions)
        self.assertNotIn('Teste de legenda',self.log.getvalue())
        self.assertEqual(self.drive.videos.return_value[0]['description'],'')
        self.model.assert_not_called()

    def test_separate_upper_button_resolved_only_by_lower_editor_row(self):
        self.setup_steps(EDITOR.replace(b'</hierarchy>',node('Avançar',bounds='[220,30][310,70]').encode()+b'</hierarchy>'))
        self.preview()
        self.assertEqual(self.actions.count(NEXT_TAP),1)
        self.assertNotIn('input tap 265 50',self.actions)
        self.model.assert_not_called()

    def test_ambiguous_lower_buttons_do_not_get_a_local_tap(self):
        another=node('Avançar',bounds='[190,660][229,702]')
        screen=EDITOR.replace(b'</hierarchy>',another.encode()+b'</hierarchy>')
        self.screens += [LIST,SHORTCUT,screen]
        self.model.return_value=base.result(certeza='baixa')
        with self.assertRaisesRegex(RuntimeError,'Sem alvo seguro'): self.preview()
        self.assertEqual(self.actions[-1],FAVORITE)
        self.model.assert_called_once()

    def test_empty_caption_fails_before_power_on(self):
        self.live()
        self.drive.videos.return_value[0]['description']=''
        with self.assertRaisesRegex(RuntimeError,'LEGENDA_REEL'): self.post()
        self.phone.call.assert_not_called()

    def test_separate_authorization_required_and_no_cleanup(self):
        self.live()
        for values in ({'AUTORIZAR':'NAO'},{'AUTORIZAR':'PUBLICAR @outra'},{'CAPA':'NAO'},
                       {'VIA_DOWNLOADS':'NAO'},{'REUSAR_MP4':''},{'LIMPAR':'SIM'},
                       {'DOCUMENTOS_DIRETO':'NAO'},{'VIA_PLAYER':'NAO'},{'MODO':'previa'},{'IA_TELA':'SIM'}):
            with self.subTest(values=values),patch.dict(os.environ,**values),self.assertRaises(RuntimeError):
                self.post()
        self.phone.call.assert_not_called()
        self.drive.videos.assert_not_called()

    def test_no_publication_if_missing_tick_or_caption(self):
        self.live()
        self.setup_steps()
        self.screens.pop(-2)
        with self.assertRaisesRegex(RuntimeError,'sem mostrar o visto'): self.post()
        self.assertFalse(self.before)
        self.assertNotIn(SHARE,self.actions)

    def test_changed_caption_before_final_tap(self):
        self.live()
        self.setup_steps()
        self.screens.append(summary('outra'))
        with self.assertRaisesRegex(RuntimeError,'Legenda divergente'): self.post()
        self.assertFalse(self.before)
        self.assertNotIn(SHARE,self.actions)

    def test_delayed_return_never_double_taps_the_tick(self):
        self.live()
        self.setup_steps()
        self.screens.insert(-1,COVER)
        self.confirmation()
        self.post()
        self.assertEqual(self.actions.count(CHECK),1)
        self.assertEqual(self.actions.count(SHARE),1)

    def test_uncertain_after_touch_blocks_retry_across_days(self):
        self.live()
        self.setup_steps()
        self.confirmation(xml(node('@teste'),node('outro','caption_text')))
        with self.assertRaisesRegex(RuntimeError,'Reel sem confirmação'): self.post()
        main.run(self.db,self.drive,self.phone,MODE,'2026-12-29')
        self.assertEqual(self.before,[('incerto',)])
        self.assertEqual(self.actions.count(SHARE),1)
        self.assertEqual(self.db.execute('SELECT estado FROM fila').fetchone(),('incerto',))

    def test_timeout_does_not_trigger_second_touch(self):
        self.live()
        self.setup_steps()
        self.screens.append(summary())
        self.lost=True
        with self.assertRaises(TimeoutError): self.post()
        self.post()
        self.assertEqual(self.before,[('incerto',)])
        self.assertIn('Desligamento confirmado',self.log.getvalue())

    def test_no_share_without_prepared_reel(self):
        self.live()
        app=instagram.Instagram(self.phone,'teste')
        with self.assertRaisesRegex(RuntimeError,'sem prévia'):
            app.share_reel(TEXT,lambda: self.fail('reserva inesperada'))
        self.phone.shell.assert_not_called()

    def test_returning_to_profile_does_not_authorize_draft_or_ambiguous_layout(self):
        for page in (summary().replace(b'Salvar rascunho',b'Outro'),
                     summary().replace(b'[167,651][310,684]',b'[20,650][132,684]'),
                     summary().replace(b'</hierarchy>',node('Compartilhar',bounds='[140,115][230,150]').encode()+b'</hierarchy>'),
                     summary().replace(b'</hierarchy>',node('Descartar',bounds='[160,650][315,690]').encode()+b'</hierarchy>'),
                     summary().replace(b'Novo reel',b'Novo post')):
            with self.assertRaises(RuntimeError):
                instagram.share_target(base.nodes(page),TEXT)

    def test_calibration_log_distinguishes_capture_from_paid_request(self):
        self.download.side_effect=HTTPError(base.LINK,403,'privado',{},None)
        self.screens += [LIST,SHORTCUT,base.UNKNOWN]
        with self.assertRaisesRegex(RuntimeError,'download do PNG .*HTTP 403') as exc:
            self.preview()
        self.assertIn('Desligamento confirmado',self.log.getvalue())
        self.assertNotIn('consulta OpenAI',self.log.getvalue())
        self.assertNotIn('privado',str(exc.exception)+self.log.getvalue())
        self.assertEqual(self.actions[-1],FAVORITE)
        self.model.assert_not_called()

    def test_android_bad_png_timeout_or_wrong_job_do_not_leak_data(self):
        for err,cause in ((URLError(TimeoutError(base.LINK)),'tempo esgotado'),(OSError('privado'),'OSError'),
                          (RuntimeError('PhoneGrid download código 12345 | privado'),'PhoneGrid código 12345')):
            self.phone.call.side_effect=err
            with self.assertRaisesRegex(RuntimeError,cause) as exc:
                visao.Vision(self.phone).read('avancar',base.nodes(base.UNKNOWN))
            self.assertIn('pedido de transferência',str(exc.exception))
            self.assertNotIn('privado',str(exc.exception))
            self.assertIn('MPCLEAN',self.phone.shell.call_args.args[0])
        with patch('visao.capture',return_value=b'invalido'), self.assertRaisesRegex(RuntimeError,'leitura do PNG'):
            visao.Vision(self.phone).read('avancar',base.nodes(base.UNKNOWN))
        self.model.assert_not_called()

    def test_nested_caption_cover_camera_roll_and_share_controls(self):
        self.live()
        self.setup_steps()
        def extra(page,child):
            return page.replace(b'</hierarchy>',child.encode()+b'</hierarchy>')
        duplicate=extra(summary(),EDIT)
        self.screens[-6]=extra(summary(HINT),node(HINT,'caption','android.widget.EditText','[18,327][300,358]'))
        self.screens[-5]=duplicate
        self.screens[-4]=extra(COVER,ROLL)
        self.screens[-1]=extra(duplicate,node('Compartilhar',bounds='[187,657][289,677]'))
        self.confirmation()
        self.post()
        self.assertEqual(self.actions.count(SHARE),1)
        self.assertEqual(self.actions.count('input tap 144 291'),1)
        self.assertEqual(self.actions.count('input tap 160 677'),1)
        self.model.assert_not_called()

    def test_advance_prevents_conflicting_action(self):
        for item in (node('Enviar',bounds='[230,658][316,702]'),
                     node('Avançar','share_button',bounds='[233,662][310,698]')):
            screen=DUP.replace(b'</hierarchy>',item.encode()+b'</hierarchy>')
            self.assertFalse(instagram.editor_next(base.nodes(screen)))

    def test_one_advance_even_when_ai_disabled_and_editor_stays_open(self):
        self.screens += [LIST,SHORTCUT,DUP,EDITOR]
        with patch.dict(os.environ,IA_VISAO='NAO'), self.assertRaisesRegex(RuntimeError,'não será repetido'):
            self.preview()
        self.assertEqual(self.actions.count(NEXT_TAP),1)

    def test_does_not_send_disallowed_profile_or_tap_on_focus_loss(self):
        self.tap_status=''
        self.screens += [LIST,SHORTCUT,DUP]
        with self.assertRaisesRegex(RuntimeError,'sem foco'): self.preview()
        self.assertEqual(self.actions[-1],FAVORITE)
        self.assertFalse(self.before)

    def test_failure_to_save_uncertain_prevents_actual_tap(self):
        self.live()
        self.setup_steps()
        self.screens.append(summary())
        app=instagram.Instagram(self.phone,'teste')
        app.prepare(DOC,TEXT,'PRIMEIRA')
        def database_failed():
            raise RuntimeError('volume cheio')
        with self.assertRaisesRegex(RuntimeError,'volume cheio'):
            app.share_reel(TEXT,database_failed)
        with self.assertRaisesRegex(RuntimeError,'sem prévia'):
            app.share_reel(TEXT,database_failed)
        self.assertFalse(self.before)
