"""Prévia pelo DocumentsUI com o MP4 já verificado. Sem acesso ao telefone ou à rede."""
import os
import unittest
from unittest.mock import patch

from instagram import Instagram, ScreenError, download_item, parse_screen
from main import run
from test_conexao import DOC
from test_mediastore import NAME
from test_reels import FEED, PROFILE_TAP, NEXT_TAP, resolver
from test_capa import EDITOR, HINT, summary, COVER, PICKER
from test_tela import node
import test_player as player


def files(*items,package='com.android.documentsui'):
    return resolver(*items,package=package)


HEADER=node('Downloads','toolbar_title','android.widget.TextView','[40,36][280,92]')
TARGET=node(NAME,'android:id/title','android.widget.TextView','[20,342][154,370]')
OTHER=TARGET.replace(NAME,'nome_privado.mp4').replace('[20,342][154,370]','[170,342][310,370]')
LIST=files(HEADER,OTHER,TARGET)
FILE_TAP='input tap 87 356'


class DownloadsTests(unittest.TestCase):
    preview=player.PlayerTests.preview

    def setUp(self):
        player.PlayerTests.setUp(self)
        # Cenários gravados até a V3.2.3. A ordem padrão nova tem testes próprios.
        self.enterContext(patch.dict(os.environ,VIA_DOWNLOADS='SIM',ORDEM_REEL='LEGENDA_PRIMEIRO'))
        self.status='Status: ok\nActivity: com.android.documentsui/.ViewDownloadsActivity'

    def shell(self,cmd):
        if cmd.startswith('am start '):
            self.assertEqual(cmd,'am start -W -a android.intent.action.VIEW_DOWNLOADS 2>&1')
            self.starts.append(cmd)
            return self.status
        return player.PlayerTests.shell(self,cmd)

    def test_open_by_name_editor_caption_first_cover_no_direct_intent(self):
        self.screens.extend([LIST,player.SHORTCUT,EDITOR,summary(HINT),summary(),COVER,PICKER,COVER,summary()])
        self.preview()
        self.assertEqual(len(self.starts),1)
        self.assertEqual(self.actions[:4],[PROFILE_TAP,FILE_TAP,player.FAVORITE,NEXT_TAP])
        self.assertIn('input tap 52 191',self.actions)
        self.assertNotIn('nome_privado',self.log.getvalue())
        self.api.assert_not_called()

    def test_feed_reopens_exact_title_in_new_position(self):
        new=files(HEADER,TARGET.replace('[20,342][154,370]','[170,342][310,370]'),
                  package='com.google.android.documentsui')
        self.screens.extend([LIST,player.SHORTCUT,FEED,new,player.SHORTCUT,EDITOR,summary(),COVER,PICKER,summary()])
        self.preview()
        self.assertEqual(len(self.starts),2)
        self.assertEqual(self.actions[:6],[PROFILE_TAP,FILE_TAP,player.FAVORITE,
                                          'input tap 240 356',player.FAVORITE,NEXT_TAP])

    def test_playback_error_even_through_files_stops_before_share(self):
        alert=player.player(node('Não é possível reproduzir este vídeo','android:id/message'),
                            node('OK','android:id/button1'))
        self.screens.extend([LIST,alert])
        with self.assertRaisesRegex(RuntimeError,'erro ao reproduzir'): self.preview()
        self.assertEqual(self.actions,[PROFILE_TAP,FILE_TAP])
        self.assertIn('Desligamento confirmado',self.log.getvalue())
        self.assertEqual(len(self.starts),1)
        self.api.assert_not_called()

    def test_block_nonunique_partial_or_disabled_titles(self):
        for listing in [files(HEADER,OTHER),files(HEADER,TARGET,TARGET),
                        files(HEADER,TARGET.replace(NAME,'meme_b180403...')),
                        files(HEADER,TARGET.replace(NAME,NAME+'.bak')),
                        files(HEADER,TARGET.replace('enabled="true"','enabled="false"')),
                        files(HEADER,TARGET.replace('android:id/title','search_src_text')),
                        files(HEADER,TARGET,node('','search','android.widget.EditText')),
                        files(HEADER,TARGET,node('OK','android:id/button1')),
                        files(HEADER.replace('Downloads','Recentes'),TARGET)]:
            with self.subTest(listing=listing):
                self.screens=[listing]
                with self.assertRaises(RuntimeError) as exc:
                    Instagram(self.phone,'teste')._player_target(DOC)
                self.assertEqual(self.actions,[])
                self.assertNotIn('nome_privado',self.log.getvalue()+str(exc.exception))

    def test_title_context_and_untrusted_package(self):
        for label in ('Arquivos em &quot;Downloads&quot;','Files in “Downloads”','Download'):
            listing=files(HEADER.replace('Downloads',label),TARGET)
            nodes=parse_screen('X',listing,downloads=True)
            self.assertEqual(download_item(nodes,NAME).get('text'),NAME)
        for package in ('com.instagram.android','com.android.permissioncontroller','example.files'):
            with self.assertRaises(ScreenError):
                parse_screen('X',files(HEADER,TARGET,package=package),downloads=True)

    def test_no_second_route_if_downloads_cannot_launch(self):
        self.status='Error: Activity not started, unable to resolve Intent'
        with self.assertRaisesRegex(RuntimeError,'abrir Downloads'): self.preview()
        self.assertEqual(self.actions,[PROFILE_TAP])
        self.assertEqual(len(self.starts),1)
        self.assertIn('Desligamento confirmado',self.log.getvalue())

    def test_uri_belongs_to_exact_copy(self):
        for uri in (DOC.replace(NAME,'meme_aaaaaaaaaaaaaaaa.mp4'),'content://media/external/video/media/7'):
            with self.assertRaisesRegex(RuntimeError,'divergente'):
                Instagram(self.phone,'teste')._player_target(uri)
        self.phone.shell.assert_not_called()

    def test_configuration_rejected_before_charging_phone(self):
        for options in ({'MODO':'publicar'},{'MODO':'galeria'},{'VIA_PLAYER':'NAO'},
                        {'LIMPAR':'SIM'},{'DOCUMENTOS_DIRETO':'NAO'},{'CAPA':'SIM'},
                        {'REUSAR_MP4':''},{'REUSAR_MP4':'../invalido.mp4'}):
            with patch.dict(os.environ,**options), self.assertRaisesRegex(RuntimeError,'VIA_DOWNLOADS'):
                run(self.db,self.drive,self.phone,os.environ['MODO'],'2026-12-28')
        self.phone.call.assert_not_called()
        self.drive.videos.assert_not_called()
