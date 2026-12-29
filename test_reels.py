import contextlib
import io
import os
import unittest
from unittest.mock import Mock, patch

from instagram import APP, Instagram, ScreenError, parse_screen, reel_component
from test_conexao import DOC
from test_mediastore import URI
from test_tela import frame, node, xml

TARGET=APP+'/com.instagram.share.handleractivity.ReelShareHandlerActivity'
OTHER=APP+'/com.instagram.share.handleractivity.StoryShareHandlerActivity'
EDITOR=xml(node('Editar vídeo'),node('Áudio'),node('Texto'),node('Voz'),
           node('Legendas'),node('Figurinhas'),node('Avançar →',bounds='[232,660][312,700]'))
FEED=xml(node('Seu story'),node('Página inicial','feed_tab'),node('Perfil','profile_tab'),
         node('Reels','clips_tab'),node('Stories'))
CAPTION=xml(node('M123','caption','android.widget.EditText'),node('Compartilhar'))
NAV=xml(node('Perfil',bounds='[255,640][285,680]'))
PROFILE=xml(node('teste','action_bar_title'),node('Editar perfil'),node('Reels'))
REELS_TAP='input tap 200 350'
NEXT_TAP='input tap 272 680'
PROFILE_TAP='input tap 270 660'


def resolver(*items,package='android'):
    return xml(*items).replace(APP.encode(),package.encode())


PICKER=resolver(node('Messages'),node('Feed'),node('Stories'),
                node('Reels',bounds='[160,330][240,370]'))


class ReelTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ,MODO='previa'))
        self.enterContext(patch('instagram.time.sleep'))
        self.log=self.enterContext(contextlib.redirect_stdout(io.StringIO()))
        self.phone=Mock()
        self.phone.shell.side_effect=self.shell
        self.app=Instagram(self.phone,'teste')
        self.targets=OTHER
        self.screens=[NAV,PROFILE]
        self.taps=[]
        self.sent=[]

    def shell(self,cmd):
        if cmd.startswith('monkey -p '+APP): return ''
        if cmd.startswith('cmd package query-activities'):
            self.assertIn('-p '+APP,cmd)
            return self.targets
        if cmd.startswith('am start '):
            self.sent.append(cmd)
            return 'Starting: Intent'
        if cmd.startswith('input tap '):
            self.taps.append(cmd)
            return ''
        if 'uiautomator dump' in cmd: return frame(self.screens.pop(0))
        if cmd.startswith('rm -f /data/local/tmp/meme_'): return ''
        self.fail('Comando inesperado '+cmd)

    def test_direct_retry_when_first_open_lands_on_feed(self):
        self.targets=OTHER+'\n'+TARGET
        self.screens.extend([FEED,EDITOR,CAPTION,CAPTION])
        self.app.prepare(DOC,'M123')
        self.assertEqual(len(self.sent),2)
        self.assertEqual(self.sent[0],self.sent[1])
        self.assertIn("-n '"+TARGET+"'",self.sent[0])
        self.assertIn(DOC,self.sent[0])
        self.assertEqual(self.taps,[PROFILE_TAP,NEXT_TAP])
        self.assertIn('feed reconhecido',self.log.getvalue())
        self.assertIn('editor de vídeo reconhecido',self.log.getvalue())

    def test_expand_picker_select_reels_retry_only_on_feed(self):
        more=resolver(node('Bluetooth'),node('Mensagens'),node('Quick Share'),
                      node('Ver tudo',bounds='[30,30][50,50]'))
        self.screens.extend([more,PICKER,FEED,PICKER,EDITOR,CAPTION,CAPTION])
        self.app.prepare(DOC,'M123')
        self.assertEqual(self.taps,[PROFILE_TAP,'input tap 40 40',REELS_TAP,REELS_TAP,NEXT_TAP])
        self.assertEqual(len(self.sent),2)
        self.assertIn(' -p '+APP,self.sent[0])

    def test_android_asks_to_open_once(self):
        prompt=resolver(node('Sempre','android:id/button_always'),
                        node('Só uma vez','android:id/button_once',bounds='[10,10][30,30]'))
        self.screens.extend([PICKER,prompt,EDITOR,CAPTION,CAPTION])
        self.app.prepare(DOC,'M123')
        self.assertEqual(self.taps,[PROFILE_TAP,REELS_TAP,'input tap 20 20',NEXT_TAP])

    def test_double_feed_stops_without_opening_reels_tab(self):
        self.screens.extend([FEED,FEED])
        with self.assertRaisesRegex(RuntimeError,'voltou ao feed'):
            self.app.prepare(DOC,'M123')
        self.assertEqual(self.taps,[PROFILE_TAP])
        self.assertEqual(len(self.sent),2)

    def test_for_publication_no_second_open(self):
        os.environ['MODO']='publicar'
        self.screens.append(FEED)
        with self.assertRaisesRegex(RuntimeError,'voltou ao feed'):
            self.app.prepare(URI,'M123')
        self.assertEqual(self.taps,[PROFILE_TAP])
        self.assertEqual(len(self.sent),1)

    def test_feed_after_advancing_never_resends(self):
        self.screens.extend([PICKER,EDITOR,FEED])
        with self.assertRaisesRegex(RuntimeError,'saiu para o feed'):
            self.app.prepare(DOC,'M123')
        self.assertEqual(len(self.sent),1)
        self.assertEqual(self.taps,[PROFILE_TAP,REELS_TAP,NEXT_TAP])

    def test_never_tap_unrelated_reels_or_next(self):
        self.targets=TARGET
        self.screens.append(xml(node('Reels'),node('Avançar')))
        with self.assertRaisesRegex(RuntimeError,'sem sinais'):
            self.app.prepare(DOC,'M123')
        self.assertEqual(self.taps,[PROFILE_TAP])

    def test_multiple_reels_fail_closed(self):
        self.screens.append(resolver(node('Feed'),node('Reels'),node('Reels')))
        with self.assertRaisesRegex(RuntimeError,'alvos encontrados 2'):
            self.app.prepare(DOC,'M123')
        self.assertEqual(self.taps,[PROFILE_TAP])

    def test_unknown_system_window_never_tapped(self):
        self.screens.append(resolver(node('Permitir'),node('Reels'),node('Ver tudo')))
        with self.assertRaisesRegex(RuntimeError,'Janela do Android'):
            self.app.prepare(DOC,'M123')
        self.assertEqual(self.taps,[PROFILE_TAP])

    def test_unrecognized_or_ambiguous_target_is_ignored(self):
        for output in [OTHER,TARGET+'\n'+APP+'/.ClipsShareHandlerActivity',
                       TARGET+'; echo fail',TARGET.replace(APP,'org.outro'),TARGET+'$Direct']:
            self.assertIsNone(reel_component(output))
        self.assertEqual(reel_component(OTHER+'\n'+TARGET),TARGET)

    def test_picker_only_available_during_sharing(self):
        with self.assertRaises(ScreenError): parse_screen('X',PICKER)
        with self.assertRaisesRegex(ScreenError,'permissão'):
            parse_screen('X',resolver(node('Permitir'),package='com.android.permissioncontroller'),True)

    def test_editor_without_verified_reel_requires_title(self):
        self.screens.extend([EDITOR,CAPTION])
        with self.assertRaisesRegex(RuntimeError,'Formato Reel'):
            self.app.prepare(DOC,'M123')
        self.assertEqual(self.taps,[PROFILE_TAP,NEXT_TAP])
