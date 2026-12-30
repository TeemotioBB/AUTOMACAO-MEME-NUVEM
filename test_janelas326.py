"""Reproduz a falha após Avançar. Usa shell local, XML sintético e o telefone simulado."""
import contextlib
import gzip
import io
import os
from pathlib import Path
import random
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch

import instagram as ig
import test_gravacao325 as video
import test_reel31 as flow
import test_legenda32 as campos
from test_tela import node, xml, frame

FOCUS='com.instagram.android/.ClipsActivity'
PRIVATE='privado_nunca_enviar'
ROOT='MPERR:ROOT'
AOSP_ERROR='ERROR: null root node returned by UiTestAutomationBridge.'
CONFIG=dict(MODO='previa',VIA_DOWNLOADS='SIM',VIA_PLAYER='SIM',CAPA='PRIMEIRA',
            IA_TELA='NAO',IA_VISAO='NAO',AUTORIZAR='NAO')


def window(tree,active='true',focused='true',kind='TYPE_APPLICATION',layer=1):
    attrs=(f'index="0" title="{PRIVATE}" bounds="[0,0][322,740]" active="{active}" '
           f'focused="{focused}" accessibility-focused="false" id="6" layer="{layer}" type="{kind}"')
    if not tree: return f'<window {attrs}/>'.encode()
    return f'<window {attrs}>'.encode()+tree.split(b'?>')[-1]+b'</window>'


def envelope(*wins,display=0):
    return (f'<?xml version="1.0" encoding="UTF-8"?><displays><display id="{display}">'.encode()
            +b''.join(wins)+b'</display></displays>')


OTHER=xml(node(PRIVATE)).replace(b'com.instagram.android',b'outro.app')
STATUS=window(OTHER,'false','false','TYPE_SYSTEM',3)
BACKGROUND=window(xml(node(PRIVATE)),'false','false','TYPE_APPLICATION',0)
ACTIVE=window(video.new_reel())
FULL=envelope(STATUS,ACTIVE,BACKGROUND)
CONFIG_SHELL="""
dumpsys() {
    echo "  mCurrentFocus=Window{ab u0 $(cat "$ACTIVITY")}"
}
sleep() { :; }
uiautomator() {
    for arg in "$@"; do destino="$arg"; done
    echo "$@" >> "$LOG"
    if [ -n "$AFTER" ]; then echo "$AFTER" > "$ACTIVITY"; fi
    if [ -n "$FAILURE" ]; then echo "$FAILURE" >&2; else cat "$SOURCE" > "$destino"; fi
}
"""


class Transporte(unittest.TestCase):
    def setUp(self):
        self.folder=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.source=self.folder/'in'
        self.activity=self.folder/'activity'
        self.log=self.folder/'log'
        self.activity.write_text(FOCUS)
        self.source.write_bytes(FULL)
        self.values=dict(os.environ,SOURCE=str(self.source),ACTIVITY=str(self.activity),
                         LOG=str(self.log),FAILURE='',AFTER='')
        self.phone=Mock()
        self.phone.shell.side_effect=self.shell
        self.app=ig.Instagram(self.phone,'teste')
        self.outputs=[]
        self.enterContext(patch.dict(os.environ,CONFIG))
        self.enterContext(patch('instagram.time.sleep'))

    def shell(self,cmd):
        self.assertNotIn('\n',cmd)
        self.assertNotIn('input tap',cmd)
        self.assertNotIn('input keyevent',cmd)
        cmd=cmd.replace('/data/local/tmp/',str(self.folder)+'/')
        proc=subprocess.run(['/bin/sh','-c',CONFIG_SHELL+cmd],env=self.values,
                            text=True,capture_output=True,timeout=5,check=True)
        self.assertFalse(proc.stderr)
        self.outputs.append(proc.stdout[:1024].strip())
        return self.outputs[-1]

    def clean(self):
        self.assertFalse(list(self.folder.glob('meme_*')))

    def test_aosp_dump_and_local_redaction(self):
        nodes=self.app._capture(True,windows=True)
        self.assertTrue(ig.find(nodes,ig.EDIT_COVER))
        self.assertIn('dump --windows',self.log.read_text())
        fmt,size,first=ig.unpack_block(self.outputs[0],0)
        body=first+b''.join(ig.unpack_block(x,i)[2] for i,x in enumerate(self.outputs[1:-1],1))
        self.assertEqual(len(body),size)
        data=gzip.decompress(body) if fmt=='G' else body
        self.assertNotIn(PRIVATE.encode(),data)
        self.assertNotIn(b'outro.app',data)
        self.assertNotIn(b'title="',data)
        self.assertIn(b'Editar capa',data)
        self.clean()

    def test_old_android_ignores_windows(self):
        self.source.write_bytes(video.new_reel())
        self.assertTrue(ig.find(self.app._capture(True,windows=True),ig.REEL_TITLES))
        self.clean()

    def test_chunked_real_shell(self):
        rand=random.Random(25)
        extra=node('Coração &amp; &lt;seguro&gt; '+rand.randbytes(1600).hex())
        self.source.write_bytes(envelope(STATUS,window(video.new_reel(extra=extra))))
        nodes=self.app._capture(True,windows=True)
        self.assertTrue(any('Coração & <seguro>' in n.get('text','') for n in nodes))
        self.assertGreater(len(self.outputs),2)
        self.clean()

    def test_lost_focus_before_read(self):
        self.activity.write_text('outra.app/.Form')
        with self.assertRaisesRegex(ig.ScreenError,'sem foco'):
            self.app._capture(True,windows=True)
        self.assertFalse(self.log.exists())
        self.clean()

    def test_focus_changed_after_read(self):
        self.values['AFTER']='outra.app/.Form'
        with self.assertRaisesRegex(ig.ScreenError,'perdeu o foco'):
            self.app._capture(True,windows=True)
        self.assertEqual(self.outputs[0],'MPERR:CHANGED')
        self.clean()

    def test_mixed_package_never_sent(self):
        self.source.write_bytes(envelope(window(OTHER)))
        with self.assertRaisesRegex(ig.ScreenError,'janela mista'):
            self.app._capture(True,windows=True)
        self.assertEqual(self.outputs[0],'MPERR:MIXED')
        self.clean()

    def test_classify_root_without_leaking_raw_message(self):
        for msg,code in [(AOSP_ERROR,ROOT),('NullPointerException: '+PRIVATE,'MPERR:NULL'),
                         ('SecurityException: null root','MPERR:PERMISSION'),
                         ('ERROR: could not get idle state.','MPERR:IDLE')]:
            self.values['FAILURE']=msg
            with self.subTest(msg=msg),self.assertRaises(ig.ScreenError):
                self.app._capture(True,guarded=True)
            self.assertEqual(self.outputs[-2],code)
            self.clean()

    def test_sequence_novo_reel_end_to_end(self):
        original=self.shell
        def simulate(cmd):
            self.values['FAILURE']='' if '--windows' in cmd else AOSP_ERROR
            return original(cmd)
        self.phone.shell.side_effect=simulate
        trace=io.StringIO()
        with contextlib.redirect_stdout(trace):
            nodes=self.app.screen('Novo reel')
        self.assertTrue(ig.caption_fields(nodes,video.TEXT))
        self.assertEqual(len(self.log.read_text().splitlines()),3)
        self.assertIn('leitura recuperada',trace.getvalue())
        self.assertNotIn(PRIVATE,trace.getvalue())
        self.clean()


class Janelas(unittest.TestCase):
    def test_refuse_non_unique_incomplete_and_suspicious(self):
        for i,payload in enumerate([
                envelope(STATUS),envelope(ACTIVE,ACTIVE),envelope(ACTIVE,display=2),
                envelope(window(None)),envelope(window(OTHER)),
                envelope(window(video.new_reel(),focused='false')),
                envelope(window(video.new_reel(),active='false')),
                envelope(window(video.new_reel(),kind='TYPE_SYSTEM')),
                envelope(ACTIVE,window(OTHER,'false','false','TYPE_ACCESSIBILITY_OVERLAY',2)),
                envelope(window(video.new_reel(),focused='false'),window(OTHER,active='false')),
                envelope(window(video.new_reel().replace(b'</hierarchy>',b'<node package="outro"/></hierarchy>'))),
                FULL[:-6],FULL+FULL,b'<!DOCTYPE x>'+FULL,xml(node(PRIVATE))+xml(node('Perfil')),
                ACTIVE,xml('<node>')]):
            with self.subTest(i=i),self.assertRaises(ig.ScreenError):
                ig.parse_screen('X',payload,windows=True)

    def test_normal_parser_does_not_pick_first_tree(self):
        with self.assertRaises(ig.ScreenError): ig.parse_screen('X',FULL)
        with self.assertRaises(ig.ScreenError): ig.parse_screen('X',envelope(ACTIVE))
        with self.assertRaises(ig.ScreenError): ig.parse_screen('X',FULL,player=True,windows=True)

    def test_no_extra_read_outside_creation_or_after_other_errors(self):
        with patch.dict(os.environ,CONFIG),patch('instagram.time.sleep'):
            for step,reason in [('Novo reel','MPERR:PERMISSION'),('Novo reel','MPERR:NULL'),
                                ('perfil',ROOT),('conferência final de Novo reel',ROOT)]:
                phone=Mock()
                phone.shell.return_value=reason
                with self.subTest(step=step,reason=reason),self.assertRaises(RuntimeError):
                    ig.Instagram(phone,'teste').screen(step)
                self.assertFalse(any('--windows' in c.args[0] for c in phone.shell.call_args_list))


class Previa(unittest.TestCase):
    ops=video.Preview.ops
    run_preview=video.Preview.run_preview
    safe=video.Preview.safe

    def setUp(self):
        video.Preview.setUp(self)
        self.responses=[ROOT,ROOT]
        self.window_reads=0

    def shell(self,cmd):
        if 'uiautomator dump' in cmd and self.actions and self.actions[-1]==self.trigger:
            self.assertNotIn('input tap',cmd)
            if self.responses: return self.responses.pop(0)
            if '--windows' in cmd:
                self.window_reads+=1
                if self.bad is not None: return self.bad
                return frame(envelope(window(self.screens.pop(0))))
        return video.Preview.shell(self,cmd)

    def simulate(self,*,when=flow.NEXT_TAP,bad=None):
        self.trigger=when
        self.bad=bad
        self.screens.extend(video.recorded())
        self.run_preview()

    def test_error_twice_recovers_after_next(self):
        self.simulate()
        self.assertFalse(self.screens)
        self.assertEqual(self.window_reads,1)
        self.assertEqual(self.actions.count(flow.NEXT_TAP),1)
        self.assertEqual(self.actions.count(video.EDIT_TAP),1)
        self.assertEqual(self.actions.count(campos.TYPE),1)
        self.assertIn('Prévia validada',self.log.getvalue())
        self.safe()

    def test_actual_sequence_from_railway_log(self):
        menu=flow.menu
        apps=['Bluetooth','Mensagens','Quick Share']
        self.screens[3:4]=[menu.player_with_toolbar(full=True),menu.chooser(*apps,'Ver tudo'),
                           menu.chooser(*apps,'Drive','Messages','Feed','Stories'),
                           menu.player_with_toolbar('Compartilhar com Reels',full=True)]
        self.screens.extend(video.recorded(video.CUSTOM+' '+video.MARK))
        self.trigger=flow.NEXT_TAP
        self.bad=None
        with patch.dict(os.environ,LEGENDA_REEL=video.CUSTOM):
            self.run_preview()
        self.assertEqual(self.window_reads,1)
        self.assertFalse(self.screens)
        self.assertFalse(self.uploads)
        self.assertEqual(self.actions.count(flow.NEXT_TAP),1)
        self.assertEqual(self.actions.count(flow.CHECK),2)
        self.assertEqual(self.actions.count("input text 'Quem%sfaria%sisso?%s#memes%sM37338ba501'"),1)
        self.assertEqual(self.log.getvalue().count('janela sem raiz acessível'),2)
        self.assertIn('leitura recuperada',self.log.getvalue())
        self.assertIn('Prévia validada',self.log.getvalue())
        self.safe()

    def test_no_second_input_to_restore_caption(self):
        self.simulate(when=campos.TYPE)
        self.assertEqual(self.window_reads,1)
        self.assertEqual(self.actions.count(campos.TYPE),1)
        self.assertEqual(self.actions.count(flow.CHECK),2)
        self.safe()

    def test_still_no_root_no_new_action(self):
        with self.assertRaisesRegex(RuntimeError,'alternativa.*sem raiz'):
            self.simulate(bad=ROOT)
        self.assertEqual(self.window_reads,1)
        self.assertEqual(self.actions.count(flow.NEXT_TAP),1)
        self.assertEqual(self.actions[-1],flow.NEXT_TAP)
        self.safe()

    def test_wrong_recovered_screen_never_repeats_advance(self):
        with self.assertRaisesRegex(RuntimeError,'não confirma Novo reel'):
            self.simulate(bad=frame(envelope(window(flow.DUP))))
        self.assertEqual(self.actions.count(flow.NEXT_TAP),1)
        self.assertEqual(self.actions[-1],flow.NEXT_TAP)
        self.safe()

    def test_no_new_action_on_incomplete_windows(self):
        with self.assertRaisesRegex(RuntimeError,'inválido ou incompleto'):
            self.simulate(bad=frame(FULL[:-8]))
        self.assertEqual(self.actions[-1],flow.NEXT_TAP)
        self.assertEqual(self.window_reads,1)
        self.safe()

    def test_no_third_read_on_lost_focus(self):
        self.responses=[ROOT,'MPERR:NOTIG']
        with self.assertRaisesRegex(RuntimeError,'sem foco'):
            self.simulate()
        self.assertEqual(self.window_reads,0)
        self.assertEqual(self.actions[-1],flow.NEXT_TAP)
        self.safe()

    def test_second_read_works(self):
        self.responses=[ROOT]
        self.simulate()
        self.assertEqual(self.window_reads,0)
        self.assertEqual(self.actions.count(flow.NEXT_TAP),1)
        self.safe()
