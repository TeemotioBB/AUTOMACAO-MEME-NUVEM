"""Fluxo do log da V2.13, OpenAI, capturas e ações. Não requer conta, aparelho ou rede."""
import base64
import contextlib
import hashlib
import io
import os
import re
import sqlite3
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from urllib.error import HTTPError

from PIL import Image

import main
import test_downloads as dl
import test_menu as menu
import visao
from instagram import Instagram, visual_point, parse_screen, ScreenError
from test_capa import (HINT, TEXT, summary, COVER, PICKER, EDITOR, ADVANCE, RECENT,
                       FIRST, SECOND, GRID, ROLL)
from test_player import SHORTCUT, FAVORITE, answer
from test_reels import NEXT_TAP, FEED
from test_tela import node, xml


def picture(size=(322,740),blank=False):
    image=Image.new('RGB',size,'white')
    if not blank:
        image.paste('blue',(232,660,312,700))
    buf=io.BytesIO()
    image.save(buf,'PNG')
    return buf.getvalue()


def surface_picture(left='Editar vídeo',right='Avançar >',color='#5456f3',preview='grey'):
    from PIL import ImageDraw,ImageFont
    image=Image.new('RGB',(320,700),'#0c1014')
    draw=ImageDraw.Draw(image)
    draw.rectangle((0,0,319,552),fill=preview)
    for box,fill,text in [((8,627,96,661),'#21252a',left),((231,627,310,661),color,right)]:
        draw.rounded_rectangle(box,radius=16,fill=fill)
        draw.text(((box[0]+box[2])//2,644),text,fill='white',anchor='mm',font=ImageFont.load_default(size=12))
    output=io.BytesIO()
    image.save(output,'PNG')
    return output.getvalue()


SURFACE=xml(node('','','android.view.SurfaceView','[0,0][320,700]'))


def result(tela='editor',alvo='avancar',x=845,y=919,certeza='alta'):
    response=answer(dict(tela=tela,alvo=alvo,certeza=certeza,x=x,y=y))
    response['usage']={'input_tokens':1742,'output_tokens':36}
    return response


def reading(stage,x,y):
    return visao.Reading(visao.TARGETS[stage][0],stage,x,y,(322,740),time.monotonic())


def nodes(screen):
    return parse_screen('X',screen)


ENV={'IA_VISAO':'SIM','IA_TELA':'NAO','OPENAI_API_KEY':'fake-private','VISAO_MAX':'3',
     'MODO':'previa','LIMPAR':'NAO','AUTORIZAR':'NAO','VIA_PLAYER':'SIM'}
PIC=picture()
UNKNOWN=xml(node('Texto'),ADVANCE)
LINK='https://get.phonegrid.com/path/privado'
HASH=hashlib.sha256(PIC).hexdigest()


class VisionIntegrationTests(unittest.TestCase):
    preview=dl.DownloadsTests.preview

    def setUp(self):
        dl.DownloadsTests.setUp(self)
        self.enterContext(patch.dict(os.environ,**ENV))
        self.model=self.enterContext(patch('visao.api',return_value=result()))
        self.download=self.enterContext(patch('visao.download_png',return_value=PIC))
        self.phone.id=7
        self.phone.call.side_effect=self.ops
        self.cleanup='MPCLEAN'
        self.download_status=20
        self.tap_status='MPVISOK'

    def ops(self,op,**data):
        if op=='download':
            self.assertRegex(data['filePath'],r'^/sdcard/Download/\.piloto_[0-9a-f]+\.png$')
            return {'id':7,'downId':372}
        if op=='download/result':
            self.assertEqual(data,{'downId':372})
            return {'status':self.download_status,'downUrl':LINK}
        self.assertIn(op,('info','powerOn','powerOff'))
        return {'envStatus':2}

    def shell(self,cmd):
        if 'screencap -p' in cmd:
            self.assertEqual(cmd.count(visao.FOCUS),2)
            return f'MPIMG {len(PIC)} {HASH}'
        if 'echo MPCLEAN' in cmd: return self.cleanup
        if 'echo MPVISOK' in cmd:
            self.assertTrue(cmd.startswith(visao.FOCUS))
            if self.tap_status=='MPVISOK':
                self.actions.append(re.search(r'input tap \d+ \d+',cmd)[0])
            return self.tap_status
        return dl.DownloadsTests.shell(self,cmd)

    def test_last_menu_trace_with_incomplete_editor_caption_and_first_photo(self):
        apps=['Bluetooth','Mensagens','Quick Share']
        self.screens.extend([dl.LIST,menu.player_with_toolbar(full=True),menu.chooser(*apps,'Ver tudo'),
                             menu.chooser(*apps,'Drive','Messages','Feed','Stories'),
                             menu.player_with_toolbar('Compartilhar com Reels',full=True),
                             UNKNOWN,UNKNOWN,summary(HINT),summary(),COVER,PICKER,COVER,summary()])
        self.preview()
        self.assertEqual(self.actions.count(NEXT_TAP),1)
        self.assertEqual(self.actions.count(FAVORITE),1)
        self.assertIn('input tap 52 191',self.actions)
        self.assertIn("input text 'Teste%sde%slegenda%sM37338ba501'",self.actions)
        self.assertNotIn('input tap 49 683',self.actions)
        self.assertIn('Reels identificado ao voltar',self.log.getvalue())
        self.assertIn('tela editor | alvo avancar',self.log.getvalue())
        self.assertIn('tokens de entrada 1742',self.log.getvalue())
        self.assertNotIn('privado',self.log.getvalue())
        self.assertNotIn('fake-private',self.log.getvalue())
        self.api.assert_not_called()
        self.model.assert_called_once()
        url,body,key=self.model.call_args.args
        self.assertEqual((url,key),(visao.ENDPOINT,'fake-private'))
        self.assertFalse(body['store'])
        self.assertTrue(body['text']['format']['strict'])
        self.assertEqual(body['max_output_tokens'],96)
        self.assertNotIn(LINK,str(body))
        self.assertNotIn(TEXT,str(body))
        self.assertNotIn('<node',str(body))
        data=body['input'][0]['content'][1]['image_url']
        self.assertTrue(data.startswith('data:image/jpeg;base64,'))
        self.assertEqual(Image.open(io.BytesIO(base64.b64decode(data.split(',')[1]))).format,'JPEG')
        self.download.assert_called_once_with(LINK,len(PIC))

    def test_unlabeled_surface_two_consistent_footers_with_video_motion_one_api_call(self):
        self.screens.extend([dl.LIST,SHORTCUT,SURFACE,SURFACE,summary(),COVER,PICKER,summary()])
        with patch('visao.capture',side_effect=[surface_picture(),surface_picture(preview='orange')]) as grab:
            self.preview()
        self.model.assert_called_once()
        self.assertEqual(grab.call_count,2)
        self.assertIn('Avançar confirmado em duas imagens',self.log.getvalue())
        self.assertRegex(self.actions[3],r'^input tap 27[01] 64[34]$')

    def test_changed_footer_does_not_advance(self):
        self.screens.extend([dl.LIST,SHORTCUT,SURFACE,SURFACE])
        with patch('visao.capture',side_effect=[surface_picture(),surface_picture(right='Enviar')]):
            with self.assertRaisesRegex(RuntimeError,'Rodapé mudou'): self.preview()
        self.model.assert_called_once()
        self.assertEqual(self.actions[-1],FAVORITE)

    def test_missing_dark_secondary_or_missing_blue_primary_blocked(self):
        for bad in (surface_picture(left=''),surface_picture(color='#444444'),surface_picture(right='')):
            self.screens=[SURFACE]
            with patch('visao.capture',return_value=bad) as grab, self.assertRaisesRegex(RuntimeError,'par de botões'):
                Instagram(self.phone,'teste')._visual_editor(nodes(SURFACE),TEXT)
            grab.assert_called_once()
        self.assertFalse(self.actions)

    def test_no_surface_fallback_when_disabled_or_conflicting(self):
        for item in (ADVANCE.replace('enabled="true"','enabled="false"'),node('Continuar'),node('Outro')):
            item=item.replace('[1,2][5,8]','[231,627][310,661]').replace('[232,660][312,700]','[231,627][310,661]')
            if 'Continuar' in item: item=item.replace('enabled="true"','enabled="false"')
            self.screens=[SURFACE.replace(b'</hierarchy>',item.encode()+b'</hierarchy>')]
            with patch('visao.capture',return_value=surface_picture()) as grab, self.assertRaises(RuntimeError):
                Instagram(self.phone,'teste')._visual_editor(nodes(SURFACE),TEXT)
            grab.assert_called_once()
        self.assertFalse(self.actions)

    def test_feed_then_incomplete_editor_uses_second_read_within_limit(self):
        self.model.side_effect=[result('feed','nenhum',0,0),result()]
        self.screens.extend([dl.LIST,SHORTCUT,xml(node('Instagram')),dl.LIST,SHORTCUT,
                             UNKNOWN,UNKNOWN,summary(),COVER,PICKER,summary()])
        self.preview()
        self.assertEqual(self.actions.count(dl.FILE_TAP),2)
        self.assertEqual(self.actions.count(NEXT_TAP),1)
        self.assertEqual(self.model.call_count,2)

    def test_local_pair_without_tools_does_not_use_credits(self):
        editor=xml(node('Editar vídeo',bounds='[8,660][90,706]'),ADVANCE)
        self.screens.extend([dl.LIST,SHORTCUT,editor,summary(),COVER,PICKER,summary()])
        self.preview()
        self.assertEqual(self.actions.count(NEXT_TAP),1)
        self.download.assert_not_called()
        self.model.assert_not_called()

    def test_vision_identifies_feed_then_reopens_once(self):
        self.model.return_value=result('feed','nenhum',0,0)
        self.screens.extend([dl.LIST,SHORTCUT,xml(node('Instagram')),dl.LIST,SHORTCUT,
                             EDITOR,summary(),COVER,PICKER,summary()])
        self.preview()
        self.assertEqual(self.actions.count(dl.FILE_TAP),2)
        self.assertEqual(self.actions.count(NEXT_TAP),1)
        self.model.assert_called_once()

    def test_loading_waits_then_recognizes_local_editor(self):
        self.model.return_value=result('carregando','nenhum',0,0)
        self.screens.extend([dl.LIST,SHORTCUT,UNKNOWN,EDITOR,summary(),COVER,PICKER,summary()])
        self.preview()
        self.assertEqual(self.actions.count(FAVORITE),1)
        self.assertEqual(self.actions.count(NEXT_TAP),1)
        self.model.assert_called_once()

    def test_three_distinct_visual_steps_with_cover(self):
        other=summary().replace(b'Editar capa',b'Alterar capa')
        # Botão estreito sem texto e sem ID. O rótulo 'Escolher da galeria' já é local.
        small=node('',bounds='[95,660][225,694]').replace('enabled="true"','enabled="true" clickable="true"')
        album=COVER.replace(ROLL.encode(),small.encode())
        self.screens.extend([dl.LIST,SHORTCUT,UNKNOWN,UNKNOWN,other,other,album,album,album,PICKER,COVER,summary()])
        self.model.side_effect=[result(),result('novo_reel','capa',447,393),
                                result('editar_capa','rolo',497,915)]
        self.preview()
        self.assertEqual(self.model.call_count,3)
        self.assertIn('input tap 144 291',self.actions)
        self.assertIn('input tap 160 677',self.actions)

    def test_limit_stops_before_another_screenshot(self):
        other=summary().replace(b'Editar capa',b'Alterar capa')
        self.screens.extend([dl.LIST,SHORTCUT,UNKNOWN,UNKNOWN,other])
        with patch.dict(os.environ,VISAO_MAX='1'),self.assertRaisesRegex(RuntimeError,'Limite'):
            self.preview()
        self.download.assert_called_once()
        self.model.assert_called_once()
        self.assertEqual(self.actions[-1],NEXT_TAP)

    def test_fresh_xml_changed_to_share_denies_tap(self):
        self.screens.extend([dl.LIST,SHORTCUT,UNKNOWN,summary(HINT)])
        with self.assertRaisesRegex(RuntimeError,'publicação'): self.preview()
        self.assertEqual(self.actions[-1],FAVORITE)
        self.assertIn('Desligamento confirmado',self.log.getvalue())

    def test_no_second_advance_even_when_it_seems_unchanged(self):
        self.screens.extend([dl.LIST,SHORTCUT,UNKNOWN,UNKNOWN,EDITOR])
        with self.assertRaisesRegex(RuntimeError,'Avançar não será repetido'): self.preview()
        self.assertEqual(self.actions.count(NEXT_TAP),1)
        self.model.assert_called_once()

    def test_sensitive_window_never_sent(self):
        for item in (node('','login_password'),node('','direct_thread'),
                     node('').replace('enabled="true"','enabled="true" password="true"')):
            with self.assertRaisesRegex(RuntimeError,'sensível'):
                visao.Vision(self.phone).read('avancar',nodes(xml(item)))
        self.phone.shell.assert_not_called()
        self.model.assert_not_called()
        with self.assertRaises(ScreenError):
            nodes(xml(ADVANCE,node('x').replace('com.instagram.android','outra.app')))

    def test_non_actionable_or_forged_output_never_tapped(self):
        for reply in (result('aviso','nenhum'),result('login','nenhum'),result(certeza='baixa'),
                      result(alvo='compartilhar'),result(x=True),result(x=-2),result(x=1001),
                      result('feed','avancar'),result('outra','nenhum'),{'status':'incomplete'},answer({})):
            self.model.return_value=reply
            with self.subTest(reply=reply),self.assertRaises(RuntimeError):
                Instagram(self.phone,'teste')._visual_editor(nodes(UNKNOWN),TEXT)
        self.assertFalse(self.actions)

    def test_download_failure_timeout_hash_mismatch_and_cleanup(self):
        for status,body,cleanup in ((30,PIC,'MPCLEAN'),(10,PIC,'MPCLEAN'),(20,PIC[:-1],'MPCLEAN'),
                                   (20,b'X'+PIC[1:],'MPCLEAN'),(20,PIC,'')):
            self.download_status=status
            self.download.return_value=body
            self.cleanup=cleanup
            with self.assertRaises(RuntimeError):
                visao.Vision(self.phone).read('avancar',nodes(UNKNOWN))
            self.assertIn('echo MPCLEAN',self.phone.shell.call_args.args[0])
        self.model.assert_not_called()

    def test_http_errors_and_timeout_no_retry_no_secret(self):
        for failure in (HTTPError(LINK,429,'fake-private',{},None),TimeoutError('fake-private')):
            self.model.side_effect=failure
            vision=visao.Vision(self.phone)
            with self.assertRaisesRegex(RuntimeError,'OpenAI') as exc:
                vision.read('avancar',nodes(UNKNOWN))
            self.assertNotIn('fake-private',str(exc.exception))
            self.assertNotIn(LINK,str(exc.exception))
            with self.assertRaisesRegex(RuntimeError,'Limite'): vision.read('avancar',nodes(UNKNOWN))
        self.assertEqual(self.model.call_count,2)

    def test_tap_expires_or_focus_changes_and_no_replay(self):
        for stale in (True,False):
            vision=visao.Vision(self.phone)
            item=vision.read('avancar',nodes(UNKNOWN))
            self.tap_status=''
            with patch('visao.time.monotonic',return_value=item.captured+(66 if stale else 1)):
                with self.assertRaisesRegex(RuntimeError,'vencida' if stale else 'Foco'):
                    vision.tap(item,'avancar',(272,680))
            with self.assertRaisesRegex(RuntimeError,'Etapa'): vision.tap(item,'avancar',(272,680))
        self.assertFalse(self.actions)

    def test_guard_before_drive_and_phone(self):
        for values in ({'MODO':'publicar'},{'VIA_PLAYER':'NAO'},{'OPENAI_API_KEY':''},
                       {'LIMPAR':'SIM'},{'IA_TELA':'SIM'},{'AUTORIZAR':'PUBLICAR @teste'},
                       {'VISAO_MAX':'4'},{'VISAO_MAX':'0'}):
            with patch.dict(os.environ,**values),self.assertRaises(RuntimeError):
                main.run(self.db,self.drive,self.phone,os.environ['MODO'],'2026-12-28')
        self.drive.videos.assert_not_called()
        self.phone.call.assert_not_called()
        self.model.assert_not_called()


class VisualPointTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ,**ENV))

    def test_other_at_same_point_or_on_center_blocks(self):
        for extra in [node('Enviar',bounds='[252,660][304,700]'),node('Descartar',bounds='[271,679][273,682]'),
                      node('OK','android:id/button1'),node('Compartilhar'),node('Editar capa')]:
            with self.assertRaises(RuntimeError):
                visual_point('avancar',reading('avancar',795,915),nodes(xml(ADVANCE,extra)))

    def test_bad_location_feed_missing_controls_changed_orientation(self):
        for page in (FEED,xml(node('')),xml(node('Avançar',bounds='[760,29][805,44]')),
                     xml(ADVANCE.replace('enabled="true"','enabled="false"')),xml(node('Avançar'))):
            with self.assertRaises(RuntimeError):
                visual_point('avancar',reading('avancar',845,919),nodes(page))

    def test_visual_controls(self):
        for stage,x,y,page,point in [
            ('primeira',162,258,PICKER,(52,191)),('concluir',910,104,COVER,(293,77)),
            ('legenda',500,460,summary(HINT),(160,342)),('capa',447,393,summary(),(144,291)),
            ('perfil',846,925,xml(node('Instagram'),node('Profile',bounds='[254,667][290,701]')),(272,684)),
            ('rolo',497,915,COVER,(160,677))]:
            self.assertEqual(visual_point(stage,reading(stage,x,y),nodes(page),TEXT),point)

    def test_first_never_camera_or_video_or_second(self):
        for text in ('Câmera','Vídeo','Foto, 0:28','post.mp4'):
            with self.assertRaises(RuntimeError):
                visual_point('primeira',reading('primeira',162,258),
                             nodes(xml(RECENT,GRID,SECOND,FIRST.replace('Foto',text))))
        with self.assertRaises(RuntimeError):
            visual_point('primeira',reading('primeira',493,258),nodes(PICKER))

    def test_cover_does_not_override_existing_caption_check(self):
        with self.assertRaisesRegex(RuntimeError,'Legenda divergente'):
            visual_point('capa',reading('capa',447,393),nodes(summary('outra')),TEXT)


class CaptureTests(unittest.TestCase):
    def test_current_focus_excludes_history_and_rejects_ambiguous_displays(self):
        app='  mCurrentFocus=Window{123 u0 com.instagram.android/.ClipsActivity}'
        old='  mCurrentFocus=Window{456 u0 other/.Old}'
        history='WINDOW MANAGER LAST ANR (dumpsys window lastanr)\n'+old+'\n'+app
        script=r'''
        dumpsys() {
            if test "$2" = displays; then printf '%s\n' "$CURRENT"
            else printf '%s\n' "$FULL"; fi
        }
        '''+visao.FOCUS
        for current,full,valid in [(app,history,True),(old,app,False),(app+'\n'+old,app,False),
                                   (app+'\n'+app,app,False),('  mCurrentFocus=null',app,False),
                                   ('',app,True),('',history,False),('',history.split('\n')[0]+'\n'+app,False)]:
            with self.subTest(current=current,full=full):
                r=subprocess.run(['/bin/sh','-c',script],env=dict(os.environ,CURRENT=current,FULL=full))
                self.assertEqual(r.returncode==0,valid)

    def test_dimensions_mask_jpeg_and_blank_or_landscape(self):
        jpeg,size=visao.prepare_image(picture((1080,2400)))
        self.assertEqual(size,(1080,2400))
        with Image.open(io.BytesIO(jpeg)) as img:
            self.assertEqual(img.size,(518,1152))
            self.assertLess(max(img.getpixel((65,10))),10)
            self.assertGreater(min(img.getpixel((65,124))),240)
            self.assertFalse(img.getexif())
        for bad in (picture(blank=True),picture((740,322)),picture((128,512)),jpeg):
            with self.assertRaises((RuntimeError,OSError)): visao.prepare_image(bad)

    def test_downurl_not_arbitrary_and_download_is_bounded(self):
        with patch('visao.build_opener') as opener:
            for link in ('file:///etc/passwd','https://example.org','http://get.phonegrid.com',
                         'https://get.phonegrid.com.fake.com/x','https://user@get.phonegrid.com',
                         'https://get.phonegrid.com:3000/','https://other.org@a.phonegrid.com/'):
                with self.assertRaises(RuntimeError): visao.download_png(link,38)
            opener.assert_not_called()
            obj=opener.return_value.open.return_value.__enter__.return_value
            obj.status=200
            obj.read.return_value=PIC
            self.assertEqual(visao.download_png(LINK,len(PIC)),PIC)
            obj.read.assert_called_once_with(len(PIC)+1)
            self.assertIsInstance(opener.call_args.args[0],visao.NoRedirect)
            self.assertIsNone(visao.NoRedirect().redirect_request())

    def test_shell_focus_and_cleanup_with_real_synthetic_png(self):
        phone=Mock(id=7)
        phone.call.side_effect=[dict(downId=17),dict(status=10),dict(status='20',downUrl=LINK)]
        with tempfile.TemporaryDirectory() as tmp, patch('visao.time.sleep'):
            fixture=Path(tmp)/'fixture.png'
            fixture.write_bytes(PIC)
            setup="""dumpsys() { echo "  mCurrentFocus=Window{abc u0 $ACTIVITY}"; }
screencap() { cat "$FIXTURE"; }
input() { echo "$@" >> "$LOG"; }
"""
            log=Path(tmp)/'log'
            def sh(command):
                return subprocess.run(['/bin/sh','-c',setup+command.replace('/sdcard/Download/',tmp+'/')],
                                      env=dict(os.environ,ACTIVITY=window,FIXTURE=str(fixture),LOG=str(log)),
                                      text=True,timeout=4,capture_output=True).stdout.strip()
            phone.shell.side_effect=sh
            for window in ('other/.Home','com.instagram.android/.LoginActivity',
                           'com.instagram.android/.DirectThreadActivity','com.instagram.android.fake/.Home'):
                with self.assertRaisesRegex(RuntimeError,'foco'): visao.capture(phone)
                self.assertEqual(sh(visao.FOCUS+' && input tap 272 680 && echo MPVISOK'),'')
            self.assertFalse(log.exists())
            phone.call.assert_not_called()
            window='com.instagram.android/.ClipsActivity'
            with patch('visao.download_png',return_value=PIC):
                self.assertEqual(visao.capture(phone),PIC)
            self.assertEqual(list(Path(tmp).glob('.piloto*')),[])
            self.assertEqual(sh(visao.FOCUS+' && input tap 272 680 && echo MPVISOK'),'MPVISOK')
            self.assertEqual(log.read_text().strip(),'tap 272 680')


class CalibrationTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ,**ENV))
        self.enterContext(patch.dict(os.environ,MODO='teste_visao',TESTE_ID='visao-fake-1'))
        self.log=self.enterContext(contextlib.redirect_stdout(io.StringIO()))
        self.api=self.enterContext(patch('visao.api',return_value=result(x=829,y=909)))
        self.phone=self.enterContext(patch('main.Phone'))
        self.drive=self.enterContext(patch('main.Drive'))
        tmp=self.enterContext(tempfile.TemporaryDirectory())
        connect=sqlite3.connect
        self.enterContext(patch('main.os.path.ismount',return_value=True))
        self.enterContext(patch('main.os.path.isdir',return_value=True))
        self.enterContext(patch('main.open',side_effect=lambda *a: open(tmp+'/fila.lock','a')))
        self.enterContext(patch('main.sqlite3.connect',side_effect=lambda *a,**k: connect(tmp+'/fila.db',**k)))

    def test_calibrate_once_with_no_drive_or_phone(self):
        main.main()
        main.main()
        self.assertIn('Teste aprovado',self.log.getvalue())
        self.assertIn('Teste já utilizado',self.log.getvalue())
        self.api.assert_called_once()
        self.drive.assert_not_called()
        self.phone.assert_not_called()

    def test_calibration_does_not_pass_edit_or_retry_on_error(self):
        self.api.return_value=result(x=190,y=909)
        with self.assertRaisesRegex(RuntimeError,'Avançar não confirmado'): main.main()
        main.main()
        self.api.assert_called_once()
        self.phone.assert_not_called()
        self.drive.assert_not_called()

    def test_disabled_or_missing_key_before_reservation(self):
        for opts in ({'IA_VISAO':'NAO'},{'OPENAI_API_KEY':''},{'MODO':'publicar'},{'AUTORIZAR':'SIM'}):
            with patch.dict(os.environ,**opts),self.assertRaises(RuntimeError): main.main()
        self.api.assert_not_called()
        self.phone.assert_not_called()
        self.drive.assert_not_called()
        self.assertNotIn('reservado',self.log.getvalue())
