"""Menus do Gallery3D. As telas são simuladas e os gestos usam um shell falso."""
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

import test_downloads as downloads
from unittest.mock import patch
from instagram import Instagram, inspect_shortcut_command, parse_screen, player_shortcut
from test_capa import EDITOR, HINT, COVER, PICKER, summary
from test_player import MENU, FAVORITE, EXPAND, SHORTCUT, player
from test_reels import PROFILE_TAP, NEXT_TAP, FEED
from test_tela import node


def chooser(*names,scroll=False,heading='Selecione um app'):
    items=[]
    for i,title in enumerate(names):
        top=90+44*i
        items.append(node(title,'android:id/title','android.widget.TextView',f'[180,{top}][300,{top+40}]'))
    group=node(heading,'','android.widget.ListView','[150,76][320,436]')
    return player(group.replace('/>',f' scrollable="{str(scroll).lower()}">'+''.join(items)+'</node>'))


def player_with_toolbar(description='',full=False):
    favorite=node('','android:id/default_activity_button','android.widget.FrameLayout','[284,40][316,72]')
    favorite=favorite.replace('enabled="true"',f'enabled="true" content-desc="{description}" clickable="true" long-clickable="true"')
    expand=node('','android:id/expand_activities_button','android.widget.FrameLayout','[232,40][276,72]')
    expand=expand.replace('enabled="true"','enabled="true" clickable="true"')
    if not full: return player(favorite,expand)
    # Simule as contagens do log sem depender de uma captura do aparelho.
    extra=[node('','movie_view_root','android.widget.RelativeLayout','[0,0][320,740]'),
           node('','surface_view','android.widget.VideoView','[0,40][320,740]')]
    extra+=[node('','','android.widget.FrameLayout')]*13
    extra+=[node('','','android.widget.ImageView').replace('enabled="true"','enabled="true" clickable="true"')]*2
    extra+=[node('','','android.widget.ImageView')]*3
    return player(favorite,expand,*extra)


UNNAMED=player_with_toolbar()
NAMED=player_with_toolbar('Compartilhar com Reels')
COLLAPSED=chooser('App privado','Drive','Atalho privado','Ver tudo')
MISSING=chooser('App privado','Drive','Atalho privado','Messages','Feed','Stories')
PREFERENCE=chooser('Reels','App privado','Drive','Ver tudo')
BACK='input keyevent KEYCODE_BACK'


class MenuTests(unittest.TestCase):
    preview=downloads.DownloadsTests.preview

    def setUp(self):
        downloads.DownloadsTests.setUp(self)
        self.inspected='MPInspected'

    def open_menu(self):
        app=Instagram(self.phone,'teste')
        with patch.object(app,'_from_downloads'):
            app._player_target(downloads.DOC)

    def shell(self,cmd):
        if 'motionevent DOWN' in cmd:
            self.assertIn('motionevent CANCEL',cmd)
            self.assertNotIn('motionevent UP',cmd)
            self.actions.append('inspeção')
            return self.inspected
        return downloads.DownloadsTests.shell(self,cmd)

    def test_first_menu_without_bluetooth_then_reels_with_punctuation(self):
        self.screens.extend([downloads.LIST,EXPAND,COLLAPSED,
                             chooser('Drive','Messages','Instagram — Feed','Stories','Instagram • Reels'),
                             EDITOR,summary(HINT),summary(),COVER,PICKER,COVER,summary()])
        self.preview()
        self.assertEqual(self.actions[:6],[PROFILE_TAP,downloads.FILE_TAP,MENU,'input tap 240 242',
                                           'input tap 240 286',NEXT_TAP])
        self.assertIn('Ver tudo acionado',self.log.getvalue())
        self.assertNotIn('privado',self.log.getvalue())
        self.api.assert_not_called()

    def test_only_reels_in_short_native_list_and_shortcut_on_retry(self):
        self.screens.extend([downloads.LIST,EXPAND,chooser('Drive','Reels','App','Ver tudo'),FEED,
                             downloads.LIST,SHORTCUT,EDITOR,summary(),COVER,PICKER,summary()])
        self.preview()
        self.assertEqual(self.actions[:7],[PROFILE_TAP,downloads.FILE_TAP,MENU,'input tap 240 154',
                                           downloads.FILE_TAP,FAVORITE,NEXT_TAP])

    def test_native_favorite_verified_without_choosing_new_default(self):
        self.screens.extend([downloads.LIST,UNNAMED,COLLAPSED,MISSING,UNNAMED,PREFERENCE,UNNAMED,
                             EDITOR,summary(),COVER,PICKER,summary()])
        self.preview()
        self.assertEqual(self.actions[:9],[PROFILE_TAP,downloads.FILE_TAP,MENU,'input tap 240 242',BACK,
                                           'inspeção',BACK,FAVORITE,NEXT_TAP])
        self.assertIn('confirmado pelas duas listas',self.log.getvalue())
        self.assertNotIn('privado',self.log.getvalue())
        self.api.assert_not_called()

    def test_reels_label_appears_after_closing_expanded_menu(self):
        apps=['Bluetooth','Mensagens','Quick Share']
        self.drive.videos.return_value[0]['description']=''
        caption=summary('M37338ba501')
        self.screens.extend([downloads.LIST,player_with_toolbar(full=True),chooser(*apps,'Ver tudo'),
                             chooser(*apps,'Drive','Messages','Feed','Stories'),player_with_toolbar('Compartilhar com Reels',full=True),
                             EDITOR,summary(HINT),caption,COVER,PICKER,COVER,caption])
        self.preview()
        self.assertEqual(self.actions[:7],[PROFILE_TAP,downloads.FILE_TAP,MENU,'input tap 240 242',
                                          BACK,FAVORITE,NEXT_TAP])
        self.assertEqual(self.actions.count(FAVORITE),1)
        self.assertNotIn('inspeção',self.actions)
        self.assertIn('Reels identificado ao voltar',self.log.getvalue())
        self.assertEqual(self.log.getvalue().count('elementos 22 | áreas de vídeo 1 | surface_view 1 | '
                                                  'raiz do filme 1 | caixas 22 | layouts 16 | clicáveis 4'),2)
        self.assertIn('títulos 7 | Ver tudo 0 | Reels 0 | Feed 1 | Stories 1',self.log.getvalue())
        self.assertIn("input text 'M37338ba501'",self.actions)
        self.assertIn('input tap 52 191',self.actions)
        self.api.assert_not_called()

    def test_reels_label_appears_when_leaving_preference_list(self):
        self.screens=[UNNAMED,MISSING,UNNAMED,PREFERENCE,NAMED]
        self.open_menu()
        self.assertEqual(self.actions,[MENU,BACK,'inspeção',BACK,FAVORITE])

    def test_return_to_player_does_not_use_old_coordinates(self):
        moved=NAMED.replace(b'[284,40][316,72]',b'[288,50][320,82]')
        self.screens=[UNNAMED,MISSING,moved]
        self.open_menu()
        self.assertEqual(self.actions,[MENU,BACK,'input tap 304 66'])

    def test_no_guess_when_the_native_button_disappears_or_is_disabled(self):
        for screen in (player(node('Reels'),node('','android:id/expand_activities_button')),
                       NAMED.replace(b'enabled="true"',b'enabled="false"',1),
                       NAMED.replace(b'clickable="true"',b'clickable="false"',1),
                       NAMED.replace(b'[284,40][316,72]',b'[0,0][0,0]')):
            with self.subTest(screen=screen):
                self.actions=[]
                self.screens=[UNNAMED,MISSING,screen]
                with self.assertRaisesRegex(RuntimeError,'Atalho padrão'):
                    self.open_menu()
                self.assertEqual(self.actions,[MENU,BACK])

    def test_different_destination_after_menu_is_not_reels(self):
        self.screens.extend([downloads.LIST,UNNAMED,MISSING,NAMED.replace(b'Reels',b'Messages')])
        with self.assertRaisesRegex(RuntimeError,'atalho do player mudou'):
            self.preview()
        self.assertEqual(self.actions,[PROFILE_TAP,downloads.FILE_TAP,MENU,BACK])
        self.assertIn('Desligamento confirmado',self.log.getvalue())
        self.api.assert_not_called()

    def test_cannot_assume_unnamed_favorite_is_reels(self):
        for preference in [chooser('Messages','App privado','Drive','Ver tudo'),
                           chooser('Reels','Outro','Drive','Ver tudo'),
                           chooser('App privado','Reels','Drive','Ver tudo'),
                           chooser('Reels','App privado','Drive','Reels'),
                           player(node('Reels'),node('Feed'))]:
            with self.subTest(preference=preference):
                self.actions=[]
                self.screens=[UNNAMED,MISSING,UNNAMED,preference]
                with self.assertRaisesRegex(RuntimeError,'confirmar Reels'):
                    self.open_menu()
                self.assertEqual(self.actions,[MENU,BACK,'inspeção'])

    def test_stops_if_the_favorite_changes_or_the_inspection_is_not_supported(self):
        self.screens=[UNNAMED,MISSING,UNNAMED,PREFERENCE,EXPAND]
        with self.assertRaisesRegex(RuntimeError,'atalho do player mudou'):
            self.open_menu()
        self.assertEqual(self.actions,[MENU,BACK,'inspeção',BACK])
        self.actions=[]
        self.inspected='MPNoCancel'
        self.screens=[UNNAMED,MISSING,UNNAMED]
        with self.assertRaisesRegex(RuntimeError,'inspeção'):
            self.open_menu()
        self.assertEqual(self.actions,[MENU,BACK,'inspeção'])

    def test_other_app_never_selected_and_no_private_label_logged(self):
        self.screens.extend([downloads.LIST,EXPAND,COLLAPSED,MISSING])
        with self.assertRaisesRegex(RuntimeError,'Menu sem destino'): self.preview()
        self.assertEqual(self.actions,[PROFILE_TAP,downloads.FILE_TAP,MENU,'input tap 240 242'])
        log=self.log.getvalue()
        self.assertIn('Reels 0 | Feed 1 | Stories 1',log)
        self.assertNotIn('privado',log)
        self.assertIn('Desligamento confirmado',log)

    def test_menu_scroll_once_only_inside_confirmed_list(self):
        top=chooser('Mensagens','Drive','Feed','Stories',scroll=True)
        end=chooser('Drive','Feed','Stories','Reels',scroll=True)
        self.screens=[EXPAND,top,end]
        self.open_menu()
        self.assertEqual(self.actions,[MENU,'input swipe 235 364 235 148 400','input tap 240 242'])
        self.actions=[]
        self.screens=[EXPAND,top,top]
        with self.assertRaises(RuntimeError): self.open_menu()
        self.assertEqual(self.actions,[MENU,'input swipe 235 364 235 148 400'])

    def test_stale_player_capture_reread_without_tapping(self):
        self.screens=[EXPAND,EXPAND,chooser('Drive','Reels',heading='Choose an app')]
        self.open_menu()
        self.assertEqual(self.actions,[MENU,'input tap 240 154'])
        self.screens=[EXPAND,EXPAND,EXPAND]
        self.actions=[]
        with self.assertRaisesRegex(RuntimeError,'não apareceu'):
            self.open_menu()
        self.assertEqual(self.actions,[MENU])

    def test_no_tap_on_ambiguous_or_wrong_destinations(self):
        for screen in (chooser('Reels','Reels'),chooser('Feed','Reels para amigos','Stories'),
                       chooser('Drive','Feed','Stories','Instagram'),chooser('Ver tudo','Ver tudo'),
                       player(node('Feed'),node('Reels').replace('text="Reels"','text="Reels" content-desc="Mensagens"')),
                       player(node('Reels'),node('Feed'),node('OK','android:id/button1'))):
            with self.subTest(screen=screen):
                self.actions=[]
                self.screens=[EXPAND,screen]
                with self.assertRaises(RuntimeError): self.open_menu()
                self.assertEqual(self.actions,[MENU])

    def test_direct_shortcut_has_unicode_spacing_or_accessibility_variant(self):
        for desc in ('Compartilhar com: \u2068Reels\u2069','Compartilhar com o app Instagram – Reels',
                     'Share with Reels (Instagram), button','Compartilhar via\u00a0Reels, botão'):
            with self.subTest(desc=desc):
                self.screens=[SHORTCUT.replace(b'Compartilhar com Reels',desc.encode())]
                self.actions=[]
                self.open_menu()
                self.assertEqual(self.actions,[FAVORITE])

    def test_shortcut_requires_consistent_child_label(self):
        def control(child):
            default=node('Instagram','android:id/default_activity_button',bounds='[284,40][316,72]')
            return player(default.replace('/>','>'+node(child)+'</node>'),
                          node('','android:id/expand_activities_button',bounds='[232,40][276,72]'))
        self.screens=[control('Reels')]
        self.open_menu()
        self.assertEqual(self.actions,[FAVORITE])
        self.actions=[]
        self.screens=[control('Messages'),MISSING]
        with self.assertRaises(RuntimeError): self.open_menu()
        self.assertEqual(self.actions,[MENU])


class InspectionCommandTests(unittest.TestCase):
    def test_cancel_without_up_and_never_press_if_no_support_or_wrong_window(self):
        _,button=player_shortcut(parse_screen('X',UNNAMED,player=True))
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'actions'
            setup="""sleep() { :; }
dumpsys() { echo "  mCurrentFocus=Window{abc u0 $WINDOW}"; }
input() {
    if test "$#" = 0; then echo "$HELP"; return 0; fi
    echo "$@" >> "$LOG"
}
"""
            window='com.android.gallery3d/.app.MovieActivity'
            help_text='motionevent <DOWN|UP|MOVE|CANCEL> <x> <y>'
            for app,help_line,status in [('other/.Home',help_text,'MPNoFocus'),(window,'motionevent DOWN|UP','MPNoCancel'),
                                         (window,help_text,'MPInspected')]:
                result=subprocess.check_output(['/bin/sh','-c',setup+inspect_shortcut_command(button)],
                                               env=dict(os.environ,WINDOW=app,HELP=help_line,LOG=str(path)),
                                               text=True,timeout=3)
                self.assertEqual(result.strip(),status)
                if status!='MPInspected': self.assertFalse(path.exists())
            self.assertEqual(path.read_text().splitlines(),['motionevent DOWN 300 56','motionevent CANCEL 300 56'])
