"""Regressão da prévia com NOREAD. Nenhum dispositivo ou serviço externo."""
import os
import unittest
from unittest.mock import patch

import colar
import test_colar330 as base


class Command(unittest.TestCase):
    def test_nonzero_probe_cannot_certify_ready(self):
        with base.Shell() as device, patch.dict(os.environ,ENTRADA_LEGENDA='CAMPO'):
            device.env['PROBE_RC']='134'
            with colar.session(device,colar.verify_jar(),base.JP) as fill:
                fill(base.JP,(540,273))
                self.assertEqual(device(device.calls[-1]),'MPCLIP_CLAIM')
            self.assertEqual(device.events(),['probe','native-probe','native-fill'])
            self.assertEqual((device.folder/'field').read_text(),base.JP)

    def test_nonzero_after_write_never_sends_a_second_action(self):
        with base.Shell() as device, patch.dict(os.environ,ENTRADA_LEGENDA='CAMPO'):
            device.env['FILL_RC']='137'
            with colar.session(device,colar.verify_jar(),base.JP) as fill:
                with self.assertRaisesRegex(RuntimeError,'EXIT137'): fill(base.JP,(540,273))
                with self.assertRaisesRegex(RuntimeError,'repetida'): fill(base.JP,(540,273))
            self.assertEqual(device.events(),['probe','fill'])
            self.assertEqual((device.folder/'field').read_text(),base.JP)

    def test_full_script_auto_and_explicit(self):
        for method in ('AUTO','CAMPO'):
            with self.subTest(method=method), base.Shell() as device, patch.dict(os.environ,ENTRADA_LEGENDA=method):
                device.env['TEST_NOREAD']='1'
                with colar.session(device,colar.verify_jar(),base.JP) as fill:
                    fill(base.JP,(540,273))
                    self.assertEqual(device(device.calls[-1]),'MPCLIP_CLAIM')
                    with self.assertRaisesRegex(RuntimeError,'repetida'): fill(base.JP,(540,273))
                self.assertEqual(device.events(),(['copy'] if method=='AUTO' else [])+['probe','fill'])
                self.assertEqual((device.folder/'field').read_text(),base.JP)
                self.assertFalse(device.out.exists())
                self.assertFalse(list(device.folder.glob('mplegenda_*')))

    def test_focus_check_precedes_action(self):
        with base.Shell() as device, patch.dict(os.environ,ENTRADA_LEGENDA='CAMPO'):
            with colar.session(device,colar.verify_jar(),base.JP) as fill:
                (device.folder/'lost').touch()
                with self.assertRaisesRegex(RuntimeError,'FOCUS'): fill(base.JP,(540,273))
            self.assertEqual(device.events(),['probe'])

    def test_no_command_with_bad_position(self):
        for pos in (None,(-1,2),('12',32),(0,True),(4,2,1)):
            with self.subTest(pos=pos),self.assertRaisesRegex(RuntimeError,'posição'):
                colar._command('mplegenda_'+'a'*24,'b'*64,'CAMPO',pos)

    def test_no_downgrade_after_other_errors(self):
        for status in ('TEXT','JAR','CHANGED','DIFFERENT','OUTPUT','DENIEDWRITE','IDENTITY','TRANSPORT'):
            with self.subTest(status=status),base.Shell() as device,patch.object(colar,'_status',return_value=status) as fn:
                with self.assertRaisesRegex(RuntimeError,status):
                    with colar.session(device,colar.verify_jar(),base.JP): self.fail()
                self.assertEqual(fn.call_count,1)


class Preview(base.Clipboard,unittest.TestCase):
    ops=base.Preview.ops
    run_preview=base.Preview.run_preview
    safe=base.Preview.safe
    delegate=base.Preview.delegate

    def setUp(self):
        base.Preview.setUp(self)
        self.enterContext(patch.dict(os.environ,ENTRADA_LEGENDA='AUTO'))
        self.ready='MPCLIP_NOREAD'
        self.ui_probe='MPCLIP_READY'
        self.native_probe='MPCLIP_READY'
        self.fill='MPCLIP_FILLED'
        self.events=[]

    def shell(self,cmd):
        if 'br.piloto.Colar copy ' in cmd: self.events.append('copy')
        self.assertNotIn('br.piloto.Colar verify ',cmd)
        if 'br.piloto.Nativo#' in cmd:
            self.assertIn('uiautomator runtest',cmd)
            self.assertIn(' -e outputFormat simple',cmd)
            if 'Nativo#testProbe' in cmd:
                self.events.append('native-probe')
                self.assertFalse(self.actions)
                self.assertNotIn('testFill',cmd)
                return self.native_probe
            self.assertIn('Nativo#testFill',cmd)
            self.assertIn(' -e x 540 -e y 273',cmd)
            self.assertIn('mkdir tecla',cmd)
            self.assertIn(colar.FOCUS,cmd)
            self.events.append('native-fill')
            if isinstance(self.fill,Exception): raise self.fill
            return self.fill
        if 'br.piloto.Campo ' in cmd:
            self.assertNotIn('input ',cmd)
            self.assertNotIn('uiautomator runtest',cmd)
            self.assertNotIn('もし人生',cmd)
            self.assertNotIn('keycombination',cmd)
            if 'Campo probe ' in cmd:
                self.events.append('probe')
                self.assertFalse(self.actions)
                return self.ui_probe
            self.assertIn('Campo fill ',cmd)
            self.assertIn('"$PWD/texto" 540 273 ',cmd)
            self.assertIn(colar.FOCUS,cmd)
            self.assertIn('mkdir tecla',cmd)
            self.events.append('fill')
            if isinstance(self.fill,Exception): raise self.fill
            return self.fill
        return super().shell(cmd)

    def success(self):
        base.ui.menu_path(self.screens)
        self.screens.extend(base.steps())
        self.run_preview()
        self.assertEqual(self.actions.count(base.ui.CHECK_TAP),2)
        self.assertEqual(self.actions.count(base.video.PHOTO_TAP),1)
        self.assertNotIn(base.old.POST_TAP,self.actions)
        self.assertIn('Prévia validada',self.log.getvalue())
        self.assertNotIn('もし人生',self.log.getvalue())
        self.assertEqual(self.data.decode(),base.JP)
        self.assertEqual(self.clean,1)
        self.assertFalse(self.pastes)
        self.safe()

    def test_reported_noread_in_full_preview(self):
        self.success()
        self.assertEqual(self.events,['copy','probe','fill'])

    def test_explicit_field_never_uses_clipboard(self):
        with patch.dict(os.environ,ENTRADA_LEGENDA='CAMPO'): self.success()
        self.assertEqual(self.events,['probe','fill'])

    def test_strict_ctrl_v_never_pastes_unverified_clipboard(self):
        with patch.dict(os.environ,ENTRADA_LEGENDA='CTRL_V'),self.assertRaisesRegex(RuntimeError,'NOREAD'):
            self.run_preview()
        self.assertEqual(self.events,['copy'])
        self.assertFalse(self.actions)
        self.safe()

    def test_probe_failure_stops_before_ig(self):
        self.ui_probe='MPCLIP_UICONNECT'
        self.native_probe='MPCLIP_UICONNECT'
        with self.assertRaisesRegex(RuntimeError,'UICONNECT'): self.run_preview()
        self.assertEqual(self.events,['copy','probe','native-probe'])
        self.assertFalse(self.actions)
        self.safe()

    def test_start_falls_back_before_any_input(self):
        self.ui_probe='MPCLIP_EXIT134'
        with patch.dict(os.environ,ENTRADA_LEGENDA='CAMPO'): self.success()
        self.assertEqual(self.events,['probe','native-probe','native-fill'])
        self.assertIn('EXIT134',self.log.getvalue())

    def test_unverified_write_does_not_fall_back(self):
        self.fill='MPCLIP_EXIT134'
        self.screens.extend(base.steps()[:6])
        with self.assertRaisesRegex(RuntimeError,'EXIT134'): self.run_preview()
        self.assertEqual(self.events,['copy','probe','fill'])
        self.assertEqual(self.actions.count(base.ui.CHECK_TAP),1)
        self.safe()

    def test_329_preview_config_understands_japanese(self):
        os.environ.pop('COLAR_LEGENDA',None)
        os.environ.pop('ENTRADA_LEGENDA',None)
        os.environ['LEGENDA_REEL']=base.JP
        self.success()
        self.assertEqual(self.events,['probe','fill'])
        self.assertIn('caracteres 105',self.log.getvalue())

    def test_329_preview_config_understands_included_file(self):
        os.environ.pop('COLAR_LEGENDA',None)
        os.environ.pop('ENTRADA_LEGENDA',None)
        self.success()
        self.assertEqual(self.events,['probe','fill'])

    def test_legacy_mode_never_changes_a_publication(self):
        os.environ.pop('COLAR_LEGENDA',None)
        os.environ.pop('ENTRADA_LEGENDA',None)
        self.assertEqual(colar.configured('publicar_reel',True),'NAO')
        os.environ['LEGENDA_REEL']='Quem faria isso? #memes'
        self.assertEqual(colar.configured('previa',True),'NAO')

    def test_keyboard_error_identifies_railway_variable(self):
        with patch.dict(os.environ,COLAR_LEGENDA='NAO',LEGENDA_REEL=base.JP):
            with self.assertRaisesRegex(RuntimeError,'Confira LEGENDA_REEL'): self.run_preview()
        with patch.dict(os.environ,COLAR_LEGENDA='NAO',LEGENDA_REEL='Teste',HASHTAGS='#アニメ'):
            with self.assertRaisesRegex(RuntimeError,'HASHTAGS'): self.run_preview()
        self.phone.call.assert_not_called()

    def test_refusal_never_retries(self):
        self.fill='MPCLIP_OCCUPIED'
        self.screens.extend(base.steps()[:6])
        with self.assertRaisesRegex(RuntimeError,'OCCUPIED'): self.run_preview()
        self.assertEqual(self.events,['copy','probe','fill'])
        self.assertEqual(self.actions.count(base.ui.CHECK_TAP),1)
        self.safe()

    def test_lost_response_never_retries(self):
        self.fill=TimeoutError('private')
        self.screens.extend(base.steps()[:6])
        with self.assertRaisesRegex(RuntimeError,'TRANSPORT'): self.run_preview()
        self.assertEqual(self.events,['copy','probe','fill'])
        self.assertNotIn('private',self.log.getvalue())
        self.safe()

    def test_missing_emoji_stops_before_tick(self):
        self.screens.extend(base.steps(base.JP[:-1]))
        with self.assertRaisesRegex(RuntimeError,'Texto divergente'): self.run_preview()
        self.assertEqual(self.actions.count(base.ui.CHECK_TAP),1)
        self.assertEqual(self.events,['copy','probe','fill'])
        self.safe()

    def test_invalid_method_before_device(self):
        with patch.dict(os.environ,ENTRADA_LEGENDA='oops'), self.assertRaisesRegex(RuntimeError,'ENTRADA_LEGENDA'):
            self.run_preview()
        self.phone.call.assert_not_called()
