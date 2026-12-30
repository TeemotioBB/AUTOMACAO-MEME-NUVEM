"""Cenários de Novo reel, Editar capa e Recentes. Sem acesso ao aparelho."""
import contextlib
import io
import os
import re
import sqlite3
import unittest
from unittest.mock import Mock, patch

from main import run
from services import Phone
from instagram import first_recent_photo, parse_screen, cover_done, Instagram
from test_conexao import DOC, SUM
from test_mediastore import DIGEST, NAME, PATH
from test_tela import frame, node, xml
from test_reels import NAV, PROFILE, TARGET, PROFILE_TAP, NEXT_TAP

HINT='Escreva uma legenda e adicione hashtags...'
TEXT='Teste de legenda M37338ba501'
ADVANCE=node('Avançar →',bounds='[232,660][312,700]')
TOOLS=[node('Texto'),node('Voz'),node('Legendas'),node('Figurinhas')]
EDITOR=xml(*TOOLS,node('Editar vídeo',bounds='[8,660][90,706]'),ADVANCE)
EDIT=node('Editar capa',bounds='[112,281][176,301]')
ROLL=node('Adicionar do rolo da câmera',bounds='[10,660][310,694]')
COVER_TITLE=node('Editar capa',bounds='[54,64][153,90]')
CROP=node('Cortar imagem do perfil',bounds='[80,180][240,210]')
TICK=node('',klass='android.widget.ImageButton',bounds='[277,61][309,93]').replace(
    'enabled="true"','enabled="true" clickable="true"')
COVER=xml(COVER_TITLE,ROLL,CROP,TICK)
RECENT=node('Recentes',bounds='[48,62][115,90]')
GRID=node('','gallery_grid','androidx.recyclerview.widget.RecyclerView','[0,98][322,740]')
FIRST=node('Foto','gallery_item','android.widget.ImageView','[0,98][104,284]')
SECOND=node('Foto','gallery_item','android.widget.ImageView','[107,98][213,284]')
PICKER=xml(RECENT,GRID,SECOND,FIRST)


def summary(text=TEXT):
    return xml(node('Novo reel'),EDIT,node(text,'caption','android.widget.EditText','[10,323][310,361]'),
               node('Salvar rascunho',bounds='[10,651][155,684]'),
               node('Compartilhar',bounds='[167,651][310,684]'))


class CoverPreviewTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ,MODO='previa',PERFIL='teste',CAPA='PRIMEIRA',
                                     LIMPAR='NAO',LEGENDAS='DESCRICAO',HASHTAGS='',
                                     DOCUMENTOS_DIRETO='SIM',REUSAR_MP4=NAME,AUTORIZAR='NAO'))
        self.enterContext(patch('instagram.time.sleep'))
        self.enterContext(patch('main.secrets.token_hex',return_value='37338ba501abcd12'))
        self.log=self.enterContext(contextlib.redirect_stdout(io.StringIO()))
        self.db=sqlite3.connect(':memory:',isolation_level=None)
        self.addCleanup(self.db.close)
        self.drive=Mock()
        self.drive.videos.return_value=[dict(name='teste.mp4',id='1',md5Checksum=DIGEST,
                                            description='Teste de legenda')]
        self.phone=Phone.__new__(Phone)
        self.phone.call=Mock(return_value={'envStatus':2})
        self.phone.shell=Mock(side_effect=self.shell)
        self.actions=[]
        self.screens=[NAV,PROFILE,EDITOR]

    def shell(self,cmd):
        if cmd=='getprop sys.boot_completed': return '1'
        if cmd.startswith('md5sum '): return DIGEST+'  /sdcard/Download/'+NAME
        if cmd.startswith('readlink '): return PATH
        if 'content read --uri '+DOC in cmd: return SUM
        if cmd.startswith('cmd package query-activities'): return TARGET
        if cmd.startswith('am start ') and DOC in cmd: return 'Starting: Intent'
        if cmd.startswith('monkey '): return ''
        if 'echo MPVISOK' in cmd:
            self.actions.append(re.search(r'input tap \d+ \d+',cmd)[0])
            return 'MPVISOK'
        if 'echo MPCAPTYPED' in cmd:
            self.actions.append(cmd.split('; ')[-1].split(' &&')[0])
            return 'MPCAPTYPED'
        if 'echo MPCAPHIDDEN' in cmd:
            self.actions.append('input keyevent 4')
            return 'MPCAPHIDDEN'
        if cmd.startswith('dumpsys input_method'): return 'mInputShown=true'
        if cmd.startswith('input '):
            self.actions.append(cmd)
            return ''
        if 'uiautomator dump' in cmd: return frame(self.screens.pop(0))
        self.fail('Comando inesperado '+cmd)

    def preview(self):
        run(self.db,self.drive,self.phone,'previa','2026-12-28')
        self.assertFalse(self.screens)
        self.assertIn('Prévia validada',self.log.getvalue())
        self.assertIn('Desligamento confirmado',self.log.getvalue())
        self.assertNotIn('input tap 238 667',self.actions)
        self.drive.item.assert_not_called()
        self.drive.download.assert_not_called()
        self.drive.archive.assert_not_called()
        self.assertIsNone(self.db.execute('SELECT 1 FROM fila').fetchone())

    def test_screens_in_order_with_keyboard_and_unlabeled_tick(self):
        self.screens += [summary(HINT),summary(),COVER,PICKER,COVER,summary()]
        self.preview()
        self.assertEqual(self.actions,[PROFILE_TAP,NEXT_TAP,'input tap 160 342',
            "input text 'Teste%sde%slegenda%sM37338ba501'",'input keyevent 4',
            'input tap 144 291','input tap 160 677','input tap 52 191','input tap 293 77'])

    def test_prefilled_caption_no_edit_video_label_and_auto_return(self):
        self.screens[-1]=xml(*TOOLS,ADVANCE)
        self.screens += [summary(),COVER,PICKER,summary()]
        self.preview()
        self.assertEqual(self.actions,[PROFILE_TAP,NEXT_TAP,'input tap 144 291',
                                       'input tap 160 677','input tap 52 191'])

    def test_label_opens_focused_caption_input(self):
        placeholder=summary(HINT).replace(b'android.widget.EditText',b'android.widget.TextView')
        edit=node('','caption','android.widget.EditText').replace('enabled="true"','enabled="true" focused="true"')
        self.screens += [placeholder,xml(edit),summary(),COVER,PICKER,summary()]
        self.preview()
        self.assertLess(self.actions.index('input keyevent 4'),self.actions.index('input tap 144 291'))

    def test_accessible_photo_description_with_timestamp(self):
        photo=FIRST.replace('Foto','Foto, 28 de dezembro de 2026, 19:52').replace('gallery_item','camera_roll_item')
        item=first_recent_photo(parse_screen('X',xml(RECENT,GRID,SECOND,photo)))
        self.assertEqual(item.get('bounds'),'[0,98][104,284]')

    def test_mismatched_caption_prevents_cover(self):
        self.screens += [summary(HINT),summary('legenda errada')]
        with self.assertRaisesRegex(RuntimeError,'Legenda divergente'):
            self.preview()
        self.assertNotIn('input tap 144 291',self.actions)
        self.assertIn('Desligamento confirmado',self.log.getvalue())

    def test_existing_text_not_replaced(self):
        self.screens += [summary('minha legenda anterior')]
        with self.assertRaisesRegex(RuntimeError,'pré-existente'):
            self.preview()
        self.assertEqual(self.actions,[PROFILE_TAP,NEXT_TAP])

    def test_caption_lost_when_returning(self):
        self.screens += [summary(),COVER,PICKER,summary(HINT)]
        with self.assertRaisesRegex(RuntimeError,'Legenda divergente'):
            self.preview()
        self.assertNotIn('Prévia validada',self.log.getvalue())
        self.assertEqual(self.actions[-1],'input tap 52 191')

    def test_no_second_advance(self):
        self.screens.append(EDITOR)
        with self.assertRaises(RuntimeError): self.preview()
        self.assertEqual(self.actions,[PROFILE_TAP,NEXT_TAP])

    def test_not_available_in_publish_or_cleanup(self):
        for mode,cleanup in [('publicar','NAO'),('previa','SIM'),('galeria','NAO')]:
            with patch.dict(os.environ,MODO=mode,LIMPAR=cleanup),self.assertRaisesRegex(RuntimeError,'CAPA=PRIMEIRA'):
                run(self.db,self.drive,self.phone,mode,'2026-12-28')
        self.phone.call.assert_not_called()
        self.drive.videos.assert_not_called()

    def test_no_other_cell_if_first_unavailable(self):
        for cells in [(SECOND,), (FIRST.replace('Foto','Vídeo'),SECOND),
                      (FIRST.replace('Foto','Câmera'),SECOND),
                      (FIRST,SECOND,node('0:28',bounds='[52,245][100,276]'))]:
            with self.subTest(cells=cells),self.assertRaises(RuntimeError):
                first_recent_photo(parse_screen('X',xml(RECENT,GRID,*cells)))

    def test_no_tap_in_other_album(self):
        self.screens += [summary(),COVER,PICKER.replace(b'Recentes',b'Favoritos')]
        with self.assertRaisesRegex(RuntimeError,'Recentes'):
            self.preview()
        self.assertEqual(self.actions[-1],'input tap 160 677')

    def test_header_confirmation_requires_cover_screen(self):
        with self.assertRaises(RuntimeError):
            cover_done(parse_screen('X',xml(node('Novo reel'),EDIT,TICK,node('Compartilhar'))))
        with self.assertRaises(RuntimeError):
            cover_done(parse_screen('X',xml(COVER_TITLE,TICK,TICK,ROLL)))

    def test_named_cover_still_selects_by_filename(self):
        app=Instagram(self.phone,'teste')
        self.screens=[COVER,xml(RECENT,GRID,SECOND.replace('Foto','alvo.png'),FIRST),
                      xml(COVER_TITLE,node('Concluir',bounds='[277,61][309,93]')),summary()]
        with patch.dict(os.environ,CAPA='SIM'):
            app.cover(parse_screen('X',summary()),'alvo.png')
        self.assertEqual(self.actions[-2:],['input tap 160 191','input tap 293 77'])
