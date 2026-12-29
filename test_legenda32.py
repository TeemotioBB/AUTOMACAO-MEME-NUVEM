"""Rótulos, foco, teclado e aprovação da prévia com dados fictícios."""
import os
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

import instagram as ig
import test_reel31 as flow
from test_capa import HINT, TEXT, COVER, PICKER, summary, TICK
from test_tela import xml, node
from test_player import SHORTCUT
from test_downloads import LIST

LABEL=summary(HINT).replace(b'android.widget.EditText',b'android.widget.TextView')
CUSTOM=b'com.instagram.ui.CaptionEditText'
EDIT=summary(HINT).replace(b'android.widget.EditText',CUSTOM)
TYPE="input text 'Teste%sde%slegenda%sM37338ba501'"
SEPARATE=xml(node('Editar legenda',bounds='[45,64][162,90]'),
             node(TEXT,'caption','android.widget.EditText',bounds='[10,135][303,415]'),TICK)


class Legenda(unittest.TestCase):
    preview=flow.ReelFlowTests.preview
    ops=flow.ReelFlowTests.ops

    def setUp(self):
        flow.ReelFlowTests.setUp(self)
        self.replies=[]
        self.commands=[]
        self.screens.extend([LIST,SHORTCUT,flow.DUP,LABEL])

    def shell(self,cmd):
        if 'echo MPCAPTYPED' in cmd:
            self.commands.append(cmd)
            if self.replies:
                result=self.replies.pop(0)
                if isinstance(result,Exception): raise result
                return result
        return flow.ReelFlowTests.shell(self,cmd)

    def success(self,*steps):
        self.screens.extend([*steps,summary(),COVER,PICKER,COVER,summary()])
        self.preview()
        self.assertEqual(self.actions.count(TYPE),1)
        self.assertEqual(self.actions.count(flow.NEXT_TAP),1)
        self.assertNotIn(flow.SHARE,self.actions)
        self.model.assert_not_called()

    def test_label_without_standard_edit(self):
        self.success(LABEL)
        self.assertIn('mInputShown',self.commands[0])

    def test_downloads_full_menu_and_custom_caption_without_ai(self):
        # Mesma sequência de telas relatada na V3.1, com teclado sem foco no XML.
        menu=flow.menu
        apps=['Bluetooth','Mensagens','Quick Share']
        self.screens[3:4]=[menu.player_with_toolbar(full=True),menu.chooser(*apps,'Ver tudo'),
                           menu.chooser(*apps,'Drive','Messages','Feed','Stories'),
                           menu.player_with_toolbar('Compartilhar com Reels',full=True)]
        self.drive.videos.return_value[0]['description']=''
        with patch.dict(os.environ,IA_VISAO='NAO',IA_TELA='NAO',OPENAI_API_KEY='',
                        LEGENDA_REEL='Teste de legenda',AUTORIZAR='NAO'):
            self.success(EDIT)
        cmds=[c.args[0] for c in self.phone.shell.call_args_list]
        dumps=[c for c in cmds if 'uiautomator dump' in c]
        self.assertTrue(all('--compressed' not in c for c in dumps[2:]))
        self.assertFalse(any('screencap' in c for c in cmds))
        self.assertIn('texto completo confirmado em Novo reel',self.log.getvalue())
        self.assertEqual(self.actions.count(flow.CHECK),1)
        self.assertNotIn('input tap 49 683',self.actions)
        self.download.assert_not_called()
        self.api.assert_not_called()

    def test_custom_no_focus(self):
        self.success(EDIT)
        self.assertIn('mInputShown',self.commands[0])

    def test_custom_with_focus(self):
        self.success(EDIT.replace(CUSTOM+b'"',CUSTOM+b'" focused="true"'))
        self.assertNotIn('dumpsys input_method',self.commands[0])

    def test_caption_screen(self):
        self.success(EDIT,SEPARATE)
        self.assertEqual(self.actions.count(flow.CHECK),2)

    def test_closed_no_input_yet(self):
        self.replies=['MPCAPCLOSED']
        self.success(LABEL,EDIT)
        self.assertEqual(self.actions.count('input tap 160 342'),2)

    def test_unknown_no_retap(self):
        self.replies=['MPCAPUNKNOWN']
        self.success(LABEL,EDIT)
        self.assertEqual(self.actions.count('input tap 160 342'),1)

    def test_focus_lost(self):
        self.replies=['MPCAPFOCUS']
        self.screens.append(LABEL)
        with self.assertRaisesRegex(RuntimeError,'Sem repetição'): self.preview()
        self.assertEqual(len(self.commands),1)
        self.assertNotIn(TYPE,self.actions)

    def test_timeout(self):
        self.replies=[TimeoutError()]
        self.screens.append(LABEL)
        with self.assertRaisesRegex(RuntimeError,'Sem repetir'): self.preview()
        self.assertEqual(len(self.commands),1)

    def test_wrong_content_before_cover(self):
        self.screens.extend([LABEL,summary('outra')])
        with self.assertRaisesRegex(RuntimeError,'divergente'): self.preview()
        self.assertEqual(self.actions.count(TYPE),1)
        self.assertNotIn('input tap 144 291',self.actions)
        self.assertNotIn(flow.SHARE,self.actions)

    def test_block_when_no_keyboard_confirmation(self):
        self.replies=['MPCAPUNKNOWN','MPCAPUNKNOWN']
        self.screens.extend([LABEL,LABEL])
        with self.assertRaisesRegex(RuntimeError,'Nenhum texto'): self.preview()
        self.assertNotIn(TYPE,self.actions)

    def test_existing_caption(self):
        self.screens.append(summary('rascunho'))
        with self.assertRaisesRegex(RuntimeError,'pré-existente'): self.preview()
        self.assertFalse(self.commands)

    def test_ambiguous_or_sensitive(self):
        for tela in [summary(HINT).replace(b'caption"',b'caption" password="true"'),
                     summary(HINT).replace(b'caption"',b'search"'),
                     xml(node('','caption','android.widget.EditText'),node('','','android.widget.EditText')),
                     summary(HINT).replace(b'com.instagram.android',b'outra')]:
            with self.assertRaises((RuntimeError,ig.ScreenError)):
                ig.caption_entry(ig.parse_screen('X',tela))

    def test_accessibility_only_exact(self):
        tela=summary().replace(('text="'+TEXT+'"').encode(),('text="" content-desc="'+TEXT+'"').encode())
        nodes=ig.parse_screen('X',tela)
        ig.checked_caption(nodes,TEXT)
        self.assertRaises(RuntimeError,ig.checked_caption,nodes,TEXT[:-1])


class Teclado(unittest.TestCase):
    def command(self,proof,ime='mInputShown=true',activity='com.instagram.android/.ClipsActivity'):
        setup="""
dumpsys() {
    if test "$1" = window; then echo "  mCurrentFocus=Window{abc u0 $ACTIVITY}"
    else echo "$IME"; fi
}
input() { echo "$@" >> "$LOG"; }
"""
        with tempfile.TemporaryDirectory() as path:
            log=Path(path)/'input.log'
            run=subprocess.run(['/bin/sh','-c',setup+ig.caption_command(TEXT,proof)],
                env=dict(os.environ,ACTIVITY=activity,IME=ime,LOG=str(log)),check=True,
                capture_output=True,text=True)
            self.assertFalse(run.stderr)
            return run.stdout.strip(),log.read_text().splitlines() if log.exists() else []

    def test_keyboard_shell(self):
        self.assertEqual(self.command('teclado'),('MPCAPTYPED',['text '+TEXT.replace(' ','%s')]))
        self.assertEqual(self.command('teclado','mInputShown=false'),('MPCAPCLOSED',[]))
        self.assertEqual(self.command('teclado',''),('MPCAPUNKNOWN',[]))
        self.assertEqual(self.command('ime'),('MPCAPNOHINT',[]))
        self.assertEqual(self.command('foco',activity='other.app/.Home'),('MPCAPFOCUS',[]))

    def test_ime_requires_instagram_caption(self):
        ime='mInputShown=true\nmInputEditorInfo:\n packageName=com.instagram.android\n hintText=Escreva uma legenda'
        self.assertEqual(self.command('ime',ime)[0],'MPCAPTYPED')
        self.assertEqual(self.command('ime',ime.replace('Escreva uma legenda','Mensagem')),('MPCAPNOHINT',[]))
        self.assertEqual(self.command('ime',ime.replace('com.instagram.android','other.app')),('MPCAPNOHINT',[]))

    def test_caption_rejected_before_command(self):
        self.assertRaises(RuntimeError,ig.caption_command,"texte' && echo x",'teclado')
