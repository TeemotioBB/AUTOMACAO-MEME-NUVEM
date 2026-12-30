"""O fluxo do mapa de 108 elementos com área de transferência simulada."""
import base64
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from xml.sax.saxutils import escape

import colar
import test_legenda329 as old
import test_gravacao325 as video
import test_visto328 as ui
import test_reel31 as flow


JP=('【#TVアニメ】『ADULTOSOFRIDOOFC』\n'
    'もし人生をやり直せるなら、過去の自分に何を伝えたい？\n'
    '「あの選択だけはするな」？それとも「もっと自分を信じろ」？\n'
    'みんなの後悔や本音をコメント欄で大募集！💭')


def screen(value,active):
    # O serializador do Android escapa as quebras de linha em atributos XML.
    return old.caption_page(escape(value,{'\n':'&#10;','"':'&quot;'}),active=active)


def steps(value=JP):
    return old.path()[:6]+[screen(value,True),screen(value,False)]


class Text(unittest.TestCase):
    def test_packaged_text(self):
        self.assertEqual(colar.text('@legenda-reel.txt',video.MARK,'EXATA'),JP)
        self.assertEqual(len(JP),105)
        self.assertEqual(len(JP.encode()),272)
        self.assertEqual(colar.text(JP.replace('\n','\r\n'),video.MARK,'EXATA'),JP)
        self.assertEqual(colar.text(JP,video.MARK,'COM_REFERENCIA'),JP+' '+video.MARK)

    def test_limits(self):
        for value in ('','   ','- \x00','[#tag](https://example.org)','字'*2201):
            with self.subTest(length=len(value)),self.assertRaises(RuntimeError):
                colar.text(value,video.MARK,'EXATA')
        self.assertEqual(colar.text('💭'*2200,video.MARK,'EXATA'),'💭'*2200)

    def test_real_shell_and_integrity(self):
        text=JP+"\n' & <texto> $(naoexecutar)  %s; 💭"*36
        with Shell() as device:
            with colar.session(device,colar.verify_jar(),text) as paste:
                paste(text)
                with self.assertRaisesRegex(RuntimeError,'repetida'): paste(text)
            self.assertEqual(device.out.read_text(),text)
            self.assertEqual(device.events(),['copy','verify','keyboard keycombination 113 50'])
            self.assertFalse(any('naoexecutar' in cmd or '💭' in cmd for cmd in device.calls))
            self.assertFalse(list(device.folder.glob('mplegenda_*')))


class Shell:
    """Executa o script pelo /bin/sh. Só as chamadas de sistema Android são simuladas."""
    def __enter__(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.folder=Path(self.tmp.name)
        self.out=self.folder/'out'
        self.calls=[]
        self.env=dict(os.environ,DIR=str(self.folder),TEST_SDK='CTRL',TEST_HELP='keycombination')
        return self

    def __exit__(self,*args):
        self.tmp.cleanup()

    def events(self):
        p=self.folder/'events'
        return p.read_text().splitlines() if p.exists() else []

    def __call__(self,command):
        script=r'''
        dumpsys() {
            if [ -f "$DIR/lost" ]; then echo 'mCurrentFocus=Window{1 u0 other/.Activity}'
            else echo 'mCurrentFocus=Window{1 u0 com.instagram.android/.MainActivity}'; fi
        }
        input() {
            if [ "$1" = "--help" ]; then echo "$TEST_HELP"; return; fi
            echo "$*" >> "$DIR/events"
            [ -z "$TEST_FAIL_KEY" ]
        }
        uiautomator() {
            test "$1" = runtest && test -r "$2" && test "$3" = -c || return 1
            case "$4" in
            br.piloto.Nativo#testProbe)
                echo native-probe >> "$DIR/events"; echo MPCLIP_READY ;;
            br.piloto.Nativo#testFill)
                echo native-fill >> "$DIR/events"
                test "$6" = tag && test "$7" = "${PWD##*/}" || return 1
                test "$9" = x && test "${10}" = 540 && test "${13}" = 273 || return 1
                cat texto > "$DIR/field"; echo MPCLIP_FILLED ;;
            *) return 1 ;;
            esac
        }
        app_process() {
            test -r "$CLASSPATH" && test "$4" = "${PWD##*/}" || return 1
            echo "$3" >> "$DIR/events"
            if [ "$2" = "br.piloto.Campo" ]; then
                case "$3" in
                probe) echo MPCLIP_READY; return "${PROBE_RC:-0}" ;;
                fill) test "$6" = 540 && test "$7" = 273 || return 1
                      cat "$5" > "$DIR/field"; echo MPCLIP_FILLED; return "${FILL_RC:-0}" ;;
                *) return 1 ;;
                esac
                return
            fi
            test "$2" = "br.piloto.Colar" || return 1
            case "$3" in
            copy) if [ -n "$TEST_NOREAD" ]; then echo MPCLIP_NOREAD; return; fi
                  cat "$5" > "$DIR/out" ;;
            verify)
                if [ -n "$TEST_BLUR" ]; then touch "$DIR/lost"; fi
                if ! cmp -s "$DIR/out" "$5"; then echo MPCLIP_CHANGED; return; fi ;;
            *) return 1 ;;
            esac
            echo "MPCLIP_MATCH$TEST_SDK"
        }
        '''
        self.calls.append(command)
        command=command.replace('/data/local/tmp/',str(self.folder)+'/')
        return subprocess.check_output(['/bin/sh','-c',script+command],text=True,env=self.env).strip()


class ShellTests(unittest.TestCase):
    def test_native_paste_on_old_or_partial_android(self):
        for sdk,helptext in [('PASTE','keycombination'),('CTRL','keyevent')]:
            with self.subTest(sdk=sdk),Shell() as device:
                device.env.update(TEST_SDK=sdk,TEST_HELP=helptext)
                with colar.session(device,colar.verify_jar(),JP) as paste: paste(JP)
                self.assertEqual(device.events(),['copy','verify','keyevent 279'])

    def test_changed_clipboard_is_never_pasted(self):
        with Shell() as device:
            with colar.session(device,colar.verify_jar(),JP) as paste:
                device.out.write_text('outro conteúdo')
                with self.assertRaisesRegex(RuntimeError,'CHANGED'): paste(JP)
            self.assertEqual(device.events(),['copy','verify'])

    def test_changed_window(self):
        for stage in ('before','after'):
            with self.subTest(stage=stage),Shell() as device:
                with colar.session(device,colar.verify_jar(),JP) as paste:
                    if stage=='before': (device.folder/'lost').touch()
                    else: device.env.update(TEST_BLUR='1')
                    with self.assertRaisesRegex(RuntimeError,'FOCUS'): paste(JP)
                self.assertEqual(device.events(),['copy'] if stage=='before' else ['copy','verify'])

    def test_bad_jar_rejected_before_copy(self):
        with Shell() as device:
            with self.assertRaisesRegex(RuntimeError,'JAR'):
                with colar.session(device,b'bad',JP): self.fail()
            self.assertEqual(device.events(),[])

    def test_reject_modified_file(self):
        with Shell() as device:
            with colar.session(device,colar.verify_jar(),JP) as paste:
                path=next(device.folder.glob('mplegenda_*/texto'))
                path.chmod(0o600)
                path.write_text('trocado')
                with self.assertRaisesRegex(RuntimeError,'TEXT'): paste(JP)
            self.assertEqual(device.events(),['copy'])

    def test_no_second_key_on_error(self):
        with Shell() as device:
            device.env['TEST_FAIL_KEY']='1'
            with colar.session(device,colar.verify_jar(),JP) as paste:
                with self.assertRaisesRegex(RuntimeError,'KEY'): paste(JP)
                with self.assertRaisesRegex(RuntimeError,'repetida'): paste(JP)
            self.assertEqual(device.events(),['copy','verify','keyboard keycombination 113 50'])

    def test_transport_replay_cannot_send_key_twice(self):
        with Shell() as device:
            with colar.session(device,colar.verify_jar(),JP) as paste:
                paste(JP)
                self.assertEqual(device(device.calls[-1]),'MPCLIP_CLAIM')
            self.assertEqual(device.events().count('keyboard keycombination 113 50'),1)

    def test_redaction(self):
        for response in ['MPCLIP_CTRL\nMPCLIP_SENT','',JP,'MPCLIP_PRIVATE']:
            with self.subTest(response=response):
                status=colar._status(lambda _: response,'test')
                self.assertIn('OUTPUT',colar._error(status,'cópia'))
                self.assertNotIn(JP,colar._error(status,'cópia'))


class Clipboard:
    def configure(self):
        self.enterContext(patch.dict(os.environ,COLAR_LEGENDA='EXATA',LEGENDA_REEL='@legenda-reel.txt',
                                     HASHTAGS='',IA_VISAO='NAO',IA_TELA='NAO'))
        self.ready='MPCLIP_CTRL'
        self.result='MPCLIP_SENT'
        self.pastes=[]
        self.data=b''
        self.clean=0

    def shell(self,cmd):
        if cmd.endswith('echo MPDIR'): return 'MPDIR'
        if cmd.endswith('echo MPWROTE'):
            if '/texto' in cmd:
                self.data+=base64.b64decode(cmd.split('printf %s ')[1].split()[0],validate=True)
            return 'MPWROTE'
        if 'br.piloto.Colar copy ' in cmd: return self.ready
        if 'br.piloto.Colar verify ' in cmd:
            self.assertIn(colar.FOCUS,cmd)
            self.assertIn('input keyboard keycombination 113 50',cmd)
            self.pastes.append(self.data.decode())
            if isinstance(self.result,Exception): raise self.result
            return self.result
        if cmd.endswith('echo MPCLEANCLIP'):
            self.clean+=1
            return 'MPCLEANCLIP'
        self.assertNotIn('input text ',cmd)
        self.assertNotIn('keyevent 66',cmd)
        return self.delegate(cmd)


class Preview(Clipboard,unittest.TestCase):
    ops=old.Preview.ops
    delegate=old.Preview.shell
    run_preview=old.Preview.run_preview
    safe=old.Preview.safe

    def setUp(self):
        old.Preview.setUp(self)
        self.configure()

    def test_four_lines(self):
        ui.menu_path(self.screens)
        self.screens.extend(steps())
        self.run_preview()
        self.assertEqual(self.pastes,[JP])
        self.assertEqual(self.actions.count(ui.CHECK_TAP),2)
        self.assertEqual(self.actions.count(video.PHOTO_TAP),1)
        self.assertNotIn(old.POST_TAP,self.actions)
        self.assertIn('Prévia validada',self.log.getvalue())
        self.assertNotIn('もし人生',self.log.getvalue())
        self.assertNotIn(base64.b64encode(JP.encode()).decode(),self.log.getvalue())
        self.assertEqual(self.clean,1)
        self.safe()

    def test_unsupported_stops_early(self):
        self.ready='MPCLIP_DENIEDWRITE'
        with self.assertRaisesRegex(RuntimeError,'DENIEDWRITE'): self.run_preview()
        self.assertFalse(self.actions)
        self.assertFalse(self.pastes)
        self.assertEqual(self.clean,1)
        self.safe()

    def test_lost_response(self):
        self.screens.extend(steps()[:6])
        self.result=TimeoutError('perda')
        with self.assertRaisesRegex(RuntimeError,'Sem repetir'): self.run_preview()
        self.assertEqual(self.pastes,[JP])
        self.assertEqual(self.clean,1)
        self.assertEqual(self.actions.count(ui.CHECK_TAP),1)
        self.safe()

    def test_no_focus_no_paste(self):
        self.screens.extend(steps()[:5]+[old.caption_page(video.HINT).replace(b'focused="true"',b'focused="false"')])
        with self.assertRaises(RuntimeError): self.run_preview()
        self.assertFalse(self.pastes)
        self.safe()

    def test_existing_text_not_overwritten(self):
        self.screens.extend(steps()[:5]+[old.caption_page('rascunho')])
        with self.assertRaises(RuntimeError): self.run_preview()
        self.assertFalse(self.pastes)
        self.safe()

    def test_missing_emoji_or_truncated(self):
        self.screens.extend(steps(JP[:-1]))
        with self.assertRaisesRegex(RuntimeError,'Texto divergente'): self.run_preview()
        self.assertEqual(self.pastes,[JP])
        self.assertEqual(self.actions.count(ui.CHECK_TAP),1)
        self.safe()

    def test_newlines_do_not_collapse(self):
        self.screens.extend(steps()[:-1]+[screen(JP.replace('\n',' '),False)])
        with self.assertRaisesRegex(RuntimeError,'Legenda divergente'): self.run_preview()
        self.assertEqual(self.pastes,[JP])
        self.assertNotIn(old.POST_TAP,self.actions)
        self.safe()

    def test_no_retry_or_fallback_on_denial(self):
        self.screens.extend(steps()[:6])
        self.result='MPCLIP_DENIEDREAD'
        with self.assertRaisesRegex(RuntimeError,'recusou'): self.run_preview()
        self.assertEqual(self.pastes,[JP])
        self.safe()

    def test_reject_wrong_config_before_phone(self):
        for env in ({'HASHTAGS':'#meme'},{'COLAR_LEGENDA':'erro'},{'LEGENDA_REEL':' '},
                    {'ORDEM_REEL':'LEGENDA_PRIMEIRO'},{'LEGENDA_REEL':'💭'*2201}):
            with patch.dict(os.environ,env),self.assertRaises(RuntimeError):
                self.run_preview()
        self.phone.call.assert_not_called()


class Simulation(Clipboard,unittest.TestCase):
    ops=old.Simulation.ops
    delegate=old.Simulation.shell
    post=old.Simulation.post

    def setUp(self):
        old.Simulation.setUp(self)
        self.configure()

    def test_no_false_confirmation_for_repeated_caption(self):
        self.screens.extend(steps()+[screen(JP,False)])
        self.post()
        self.assertEqual(self.pastes,[JP])
        self.assertEqual(self.actions.count(old.POST_TAP),1)
        self.assertEqual(self.db.execute('SELECT estado FROM fila').fetchall(),[('incerto',)])

    def test_post_with_reference_uses_unique_marker(self):
        value=JP+' '+video.MARK
        self.screens.extend(steps(value)+[screen(value,False),flow.NAV,flow.PROFILE,flow.POST_GRID,flow.POST])
        with patch.dict(os.environ,COLAR_LEGENDA='COM_REFERENCIA'): self.post()
        self.assertEqual(self.pastes,[value])
        self.assertEqual(self.before,[('incerto',)])
        self.assertEqual(self.db.execute('SELECT estado FROM fila').fetchall(),[('confirmado',)])
