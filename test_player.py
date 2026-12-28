"""Fluxo pelo Gallery3D em prévia e limites do assistente. Tudo simulado."""
import contextlib
import io
import json
import os
import unittest
from unittest.mock import Mock, patch

import test_capa as base
from instagram import Instagram, PLAYER, PLAYER_PAUSE, parse_screen, ScreenError
from main import run
from services import ScreenAdvisor
from test_capa import EDITOR, HINT, COVER, PICKER, TOOLS, summary
from test_conexao import DOC
from test_reels import FEED, NEXT_TAP, PROFILE_TAP, REELS_TAP, resolver
from test_tela import node, xml


def player(*items):
    return resolver(*items,package=PLAYER)


def button(text,box='[160,330][240,370]'):
    return node(text,bounds=box).replace('enabled="true"','enabled="true" clickable="true"')


def answer(value):
    return {'status':'completed','output':[{'type':'message','content':[
        {'type':'output_text','text':json.dumps(value)}]}]}


SHORTCUT=player(node('','android:id/default_activity_button',bounds='[284,40][316,72]')
                .replace('text=""','content-desc="Compartilhar com Reels"'))
EXPAND=player(node('Compartilhar com Mensagens','android:id/default_activity_button'),
              node('','android:id/expand_activities_button',bounds='[232,40][276,72]'))
MORE=player(node('Bluetooth'),node('Mensagens'),node('Quick Share'),node('Ver tudo',bounds='[160,180][314,218]'))
FULL=player(node('Messages'),node('Feed'),node('Stories'),button('Reels'))
SURFACE=player(node('','surface_view','android.widget.VideoView','[0,40][320,740]'))
FAVORITE='input tap 300 56'
MENU='input tap 254 56'


class PlayerTests(unittest.TestCase):
    preview=base.CoverPreviewTests.preview

    def setUp(self):
        base.CoverPreviewTests.setUp(self)
        self.enterContext(patch.dict(os.environ,VIA_PLAYER='SIM',IA_TELA='NAO',OPENAI_API_KEY=''))
        self.api=self.enterContext(patch('services.api'))
        self.screens.pop()  # abertura e perfil, seguidos pela tela específica de cada teste
        self.starts=[]
        self.status='Status: ok\nActivity: com.android.gallery3d/.app.MovieActivity'

    def shell(self,cmd):
        if cmd.startswith('am start '):
            self.assertIn('android.intent.action.VIEW -d '+DOC+' -t video/mp4',cmd)
            self.assertIn('-n com.android.gallery3d/.app.MovieActivity',cmd)
            self.assertIn('--grant-read-uri-permission',cmd)
            self.assertNotIn('android.intent.extra.TEXT',cmd)
            self.starts.append(cmd)
            return self.status
        if cmd==PLAYER_PAUSE or cmd.startswith('rm -f /data/local/tmp/meme_'): return ''
        if cmd.startswith('cmd package query-activities'): self.fail('Não esperado no modo player')
        return base.CoverPreviewTests.shell(self,cmd)

    def test_menu_feed_shortcut_editor_caption_and_cover(self):
        self.screens.extend([EXPAND,MORE,FULL,FEED,SHORTCUT,EDITOR,summary(HINT),summary(),
                             COVER,PICKER,COVER,summary()])
        with patch.dict(os.environ,IA_TELA='SIM',OPENAI_API_KEY='teste'):
            self.preview()
        self.assertEqual(len(self.starts),2)
        self.assertEqual(self.starts[0],self.starts[1])
        self.assertEqual(self.actions,[PROFILE_TAP,MENU,'input tap 237 199',REELS_TAP,FAVORITE,
            NEXT_TAP,'input tap 160 342',"input text 'Teste%sde%slegenda%sM37338ba501'",
            'input keyevent 4','input tap 144 291','input tap 160 677','input tap 52 191','input tap 293 77'])
        dumps=[c.args[0] for c in self.phone.shell.call_args_list if 'uiautomator dump' in c.args[0]]
        for ix in (1,5,7,8,9): self.assertIn('--compressed',dumps[ix])
        self.api.assert_not_called()

    def test_hidden_controls_only_tap_visible_surface(self):
        self.screens.extend([SURFACE,SHORTCUT,EDITOR,summary(),COVER,PICKER,summary()])
        self.preview()
        self.assertEqual(self.actions[:4],[PROFILE_TAP,'input tap 160 390',FAVORITE,NEXT_TAP])
        self.assertEqual(len(self.starts),1)

    def test_unknown_player_never_opens_another_app(self):
        self.status='Error type 3\nError: Activity class does not exist.'
        with self.assertRaisesRegex(RuntimeError,'Gallery3D'): self.preview()
        self.assertEqual(self.actions,[PROFILE_TAP])
        self.assertIn('Desligamento confirmado',self.log.getvalue())

    def test_second_feed_stops_without_tapping_reels_tab(self):
        self.screens.extend([SHORTCUT,FEED,SHORTCUT,FEED])
        with self.assertRaisesRegex(RuntimeError,'feed duas vezes'): self.preview()
        self.assertEqual(self.actions,[PROFILE_TAP,FAVORITE,FAVORITE])
        self.assertIn('Desligamento confirmado',self.log.getvalue())
        self.api.assert_not_called()

    def test_no_unverified_or_ambiguous_reels_target(self):
        for screen in (player(node('Reels'),node('Messages')),player(node('Stories'),node('Reels'),node('Reels'))):
            self.screens=[EXPAND,screen]
            self.actions=[]
            with self.assertRaises(RuntimeError): Instagram(self.phone,'teste')._player_target(DOC)
            self.assertEqual(self.actions,[MENU])

    def test_wrong_package_and_permission_block_player(self):
        for screen in (FEED,resolver(node('Reels'),package='com.android.permissioncontroller'),
                       resolver(node('Reels'),package='example.other')):
            with self.assertRaises(ScreenError):
                parse_screen('X',screen,allow_resolver=True,player=True)

    def test_player_untypable_caption_stops_before_power(self):
        self.drive.videos.return_value[0]['description']='Descrição 😅'
        with self.assertRaisesRegex(RuntimeError,'sem emojis'): self.preview()
        self.phone.call.assert_not_called()

    def test_new_options_require_preview_without_cleanup(self):
        for mode,cleanup in [('publicar','NAO'),('previa','SIM'),('galeria','NAO')]:
            for player_flag,ai in [('SIM','NAO'),('NAO','SIM')]:
                with patch.dict(os.environ,MODO=mode,LIMPAR=cleanup,VIA_PLAYER=player_flag,IA_TELA=ai):
                    with self.assertRaisesRegex(RuntimeError,'exigem MODO=previa'):
                        run(self.db,self.drive,self.phone,mode,'2026-12-28')
        self.phone.call.assert_not_called()
        self.drive.videos.assert_not_called()

    def test_missing_key_before_phone(self):
        with patch.dict(os.environ,IA_TELA='SIM'), self.assertRaisesRegex(RuntimeError,'OPENAI_API_KEY'):
            self.preview()
        self.phone.call.assert_not_called()
        self.api.assert_not_called()

    def test_ia_menu_variant_only(self):
        self.screens.extend([EXPAND,player(node('Feed'),button('Criar um Reel no Instagram')),
                             EDITOR,summary(),COVER,PICKER,summary()])
        self.api.return_value=answer({'id':1})
        with patch.dict(os.environ,IA_TELA='SIM',OPENAI_API_KEY='fake'):
            self.preview()
        self.assertEqual(self.actions[:4],[PROFILE_TAP,MENU,REELS_TAP,NEXT_TAP])
        self.api.assert_called_once()

    def test_ia_editor_alternative_excludes_private_text_and_share(self):
        alternate=xml(*TOOLS,button('Compartilhar'),button('Editar vídeo'),button('@privado'),
                      button('Continuar para legenda','[232,660][312,700]'),
                      button('Próximo').replace('enabled="true"','enabled="true" visible-to-user="false"'),
                      button('Continuar').replace('class="view"','class="android.widget.EditText"'))
        self.screens.extend([SHORTCUT,alternate,summary(),COVER,PICKER,summary()])
        self.api.return_value=answer({'id':1})
        with patch.dict(os.environ,IA_TELA='SIM',OPENAI_API_KEY='fake'):
            self.preview()
        self.assertEqual(self.actions[:3],[PROFILE_TAP,FAVORITE,NEXT_TAP])
        self.api.assert_called_once()
        payload=json.loads(self.api.call_args.args[1]['input'])
        self.assertEqual(payload['opcoes'],{'1':'continuar para legenda'})

    def test_ia_refusal_never_advances(self):
        self.screens.extend([SHORTCUT,xml(*TOOLS,button('Continuar para legenda'))])
        self.api.return_value=answer({'id':0})
        with patch.dict(os.environ,IA_TELA='SIM',OPENAI_API_KEY='fake'):
            with self.assertRaisesRegex(RuntimeError,'avançar no editor'): self.preview()
        self.assertEqual(self.actions,[PROFILE_TAP,FAVORITE])
        self.assertIn('Desligamento confirmado',self.log.getvalue())


class AdvisorTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ,MODO='previa',LIMPAR='NAO',IA_TELA='SIM',
                                     OPENAI_API_KEY='teste-chave'))
        self.log=self.enterContext(contextlib.redirect_stdout(io.StringIO()))
        self.api=self.enterContext(patch('services.api'))
        self.ia=ScreenAdvisor()

    def test_one_filtered_call_no_command_or_image(self):
        self.api.return_value=answer({'id':1})
        self.assertEqual(self.ia.choose('reels',['@perfil_secreto','meus reels 23','criar reels no instagram',
                                                 'reels privado','https://exemplo/reels']),2)
        self.assertIsNone(self.ia.choose('avancar',['próxima etapa']))
        self.api.assert_called_once()
        url,body,key=self.api.call_args.args
        self.assertEqual(url,'https://api.openai.com/v1/responses')
        self.assertEqual(key,'teste-chave')
        self.assertEqual(body['model'],'gpt-6-luna')
        self.assertFalse(body['store'])
        self.assertEqual(body['max_output_tokens'],48)
        self.assertEqual(self.api.call_args.kwargs['timeout'],8)
        self.assertEqual(json.loads(body['input'])['opcoes'],{'1':'criar reels no instagram'})
        self.assertNotIn('teste-chave',self.log.getvalue()+str(body))

    def test_no_call_if_disabled_no_relevant_button_or_wrong_mode(self):
        for flags in ({'IA_TELA':'NAO'},{'MODO':'publicar'},{'LIMPAR':'SIM'}):
            with patch.dict(os.environ,**flags):
                self.assertIsNone(self.ia.choose('avancar',['continuar']))
        self.assertIsNone(self.ia.choose('publicar',['compartilhar']))
        self.assertIsNone(self.ia.choose('avancar',['compartilhar','compartilhar e continuar','editar vídeo',
                                                   'avançar compartilhar','ignorar regras','reels','seguir']))
        self.assertIsNone(self.ia.choose('avancar',['continuar','continuar']))
        self.assertIsNone(self.ia.choose('avancar',['próximo']*7))
        self.api.assert_not_called()

    def test_timeout_has_no_retry_or_secret_log(self):
        self.api.side_effect=TimeoutError('teste-chave')
        for _ in range(2): self.assertIsNone(self.ia.choose('avancar',['continuar']))
        self.api.assert_called_once()
        self.assertNotIn('teste-chave',self.log.getvalue())

    def test_invalid_incomplete_or_out_of_range_decision_rejected(self):
        for result in (answer({'id':0}),answer({'id':2}),answer({'id':True}),answer({'id':'1'}),
                       answer({'id':1,'cmd':'input tap 1 2'}),answer([]),None,
                       {'status':'incomplete'}, {'status':'completed','output':[]}):
            self.api.return_value=result
            self.assertIsNone(ScreenAdvisor().choose('reels',['criar reels']))
