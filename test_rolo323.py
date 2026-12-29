"""Simula a prévia da V3.2.2 que parou em Editar capa. Sem rede e sem telefone."""
import os
import unittest
from unittest.mock import patch

import instagram as ig
import test_auto322 as auto
import test_reel31 as flow
import test_legenda32 as campos
from test_capa import (COVER, COVER_TITLE, CROP, FIRST, GRID, RECENT,
                       ROLL, SECOND, TICK, PICKER, TEXT, summary)
from test_tela import node, xml
from test_player import SHORTCUT

EDIT_TAP='input tap 144 291'
ROLL_TAP='input tap 160 677'
PHOTO_TAP='input tap 52 191'
BOX='[10,660][310,694]'


def button(text='',rid='',box=BOX):
    return node(text,rid,'android.widget.Button',box).replace('enabled="true"','enabled="true" clickable="true"')


def page(*controls):
    return xml(COVER_TITLE,CROP,TICK,*controls)


def read(screen):
    return ig.parse_screen('X',screen)


BLANK=page(button())
LOADING=xml(COVER_TITLE,CROP,TICK)
ALT=page(button('Escolher da galeria'))
SPLIT=button().replace('/>','>')+node('Adicionar do',bounds='[70,668][148,686]')+node(
    'rolo da câmera',bounds='[148,668][259,686]')+'</node>'


class Rolo(unittest.TestCase):
    ops=auto.AutoTests.ops
    shell=auto.AutoTests.shell
    execute=auto.AutoTests.execute

    def setUp(self):
        auto.AutoTests.setUp(self)
        self.probe=auto.HASH+'  -'
        self.screens.extend([auto.LIST,SHORTCUT,flow.DUP,campos.LABEL,campos.EDIT,summary()])

    def assert_off(self):
        self.assertIn('Desligamento confirmado',self.log.getvalue())
        self.assertNotIn(flow.SHARE,self.actions)
        self.assertNotIn(TEXT,self.log.getvalue())
        self.assertFalse(self.uploads)
        self.assertIsNone(self.db.execute('SELECT 1 FROM fila').fetchone())
        self.model.assert_not_called()
        self.download.assert_not_called()
        self.drive.download.assert_not_called()
        self.drive.archive.assert_not_called()
        self.assertFalse(any('screencap' in c.args[0] for c in self.phone.shell.call_args_list))

    def success(self,*views,edits=1,rolls=1):
        self.screens.extend(views)
        self.screens.append(summary())
        self.execute()
        self.assertFalse(self.screens)
        self.assertEqual(self.actions.count(EDIT_TAP),edits)
        self.assertEqual(self.actions.count(ROLL_TAP),rolls)
        self.assertEqual(self.actions.count(PHOTO_TAP),1)
        self.assertEqual(self.actions.count(flow.CHECK),1)
        self.assertEqual(self.actions.count(campos.TYPE),1)
        self.assertEqual(self.actions.count(flow.NEXT_TAP),1)
        self.assertIn('Prévia validada',self.log.getvalue())
        self.assert_off()

    def blocked(self,*views):
        self.screens.extend(views)
        with self.assertRaises(RuntimeError): self.execute()
        self.assertNotIn('Prévia validada',self.log.getvalue())
        self.assertNotIn(ROLL_TAP,self.actions)
        self.assertNotIn(PHOTO_TAP,self.actions)
        self.assertNotIn(flow.CHECK,self.actions)
        self.assert_off()

    def test_latest_trace_menu_and_full_caption_then_accessibility_label(self):
        menu=flow.menu
        apps=['Bluetooth','Mensagens','Quick Share']
        self.screens[3:4]=[menu.player_with_toolbar(full=True),menu.chooser(*apps,'Ver tudo'),
                           menu.chooser(*apps,'Drive','Messages','Feed','Stories'),
                           menu.player_with_toolbar('Compartilhar com Reels',full=True)]
        desc=button('Adicionar\u00a0do rolo\nda ca\u0302mera\u200f, Botão').replace('text="','content-desc="')
        self.success(page(desc),PICKER,COVER)
        self.assertIn('Rolo da câmera acionado por rótulo',self.log.getvalue())

    def test_alternate_gallery_label(self):
        self.success(ALT,PICKER,ALT)

    def test_split_button(self):
        self.success(page(SPLIT),PICKER,COVER)

    def test_id_without_text(self):
        self.success(page(button('','com.instagram.android:id/clips_cover_add_from_gallery_button')),PICKER,COVER)
        self.assertIn('acionado por identificador',self.log.getvalue())

    def test_both_title_and_recent_with_accessibility_suffix(self):
        cover=COVER.replace(b'Editar capa', 'Editar capa, botão'.encode())
        picker=PICKER.replace(b'Recentes','Recentes, botão'.encode())
        self.success(cover,picker,cover)

    def test_loading_without_double_tap(self):
        self.success(LOADING,COVER,COVER,PICKER,COVER)

    def test_previous_page_returned_once(self):
        self.success(summary(),COVER,PICKER,COVER)

    def test_same_summary_confirmed_twice_after_first_tap(self):
        self.success(summary(),summary(),COVER,PICKER,COVER,edits=2)

    def test_no_third_attempt(self):
        self.blocked(summary(),summary(),summary())
        self.assertEqual(self.actions.count(EDIT_TAP),2)

    def test_never_retap_if_caption_changed(self):
        self.blocked(summary(),summary('Alterada'))
        self.assertEqual(self.actions.count(EDIT_TAP),1)

    def test_blank_footer_stable_twice(self):
        self.success(BLANK,BLANK,PICKER,COVER)
        self.assertIn('confirmado em duas leituras',self.log.getvalue())

    def test_unrelated_label_inside_blank_footer(self):
        self.blocked(page(button(),node('Excluir',bounds='[25,664][70,690]')))

    def test_warning_over_edit_cover(self):
        self.screens[-1]=summary().replace(b'</hierarchy>',button('Enviar',box='[110,280][180,305]').encode()+b'</hierarchy>')
        self.blocked()
        self.assertNotIn(EDIT_TAP,self.actions)

    def test_blank_footer_moved(self):
        self.blocked(BLANK,page(button(box='[10,637][310,671]')))

    def test_blank_footer_without_context_rejected(self):
        screen=xml(COVER_TITLE,TICK,button())
        self.blocked(screen,screen)

    def test_blank_footer_cannot_be_used_in_publish(self):
        with patch.dict(os.environ,MODO='publicar_reel'):
            self.assertIsNone(ig.roll_target(read(BLANK),1)[1])

    def test_recent_already_open(self):
        self.success(PICKER,COVER,rolls=0)

    def test_disabled_roll_no_tap(self):
        disabled=page(button('Adicionar da galeria').replace('enabled="true"','enabled="false"'))
        self.blocked(disabled,disabled)

    def test_roll_control_double_description(self):
        self.success(page(ROLL,button('Adicionar da galeria',box='[80,665][240,689]')),PICKER,COVER)

    def test_distinct_roll_destinations_blocked(self):
        self.blocked(page(ROLL,button('Add from gallery',box='[10,550][310,592]')))

    def test_ui_alert_never_tapped(self):
        self.blocked(page(ROLL,node('OK','android:id/button1')))

    def test_publication_controls_in_foot_area_are_blocked(self):
        self.blocked(page(ROLL,button('Compartilhar, botão')))
        self.assertEqual(self.actions.count(EDIT_TAP),1)

    def test_bad_action_id(self):
        self.blocked(page(button('Adicionar da galeria','publish_button')))

    def test_unrelated_top_text_and_private_label(self):
        unclear=xml(node('Texto privado'),button('Adicionar da galeria'))
        self.blocked(unclear,unclear)
        self.assertNotIn('Texto privado',self.log.getvalue())

    def test_unknown_screen_aborts_with_diagnostics(self):
        self.blocked(LOADING,LOADING)
        self.assertIn('tela editar capa',self.log.getvalue())
        self.assertIn('recorte 1 | rolo 0',self.log.getvalue())

    def test_does_not_tap_on_camera_or_video(self):
        self.screens.extend([COVER,xml(RECENT,GRID,FIRST.replace('Foto','Vídeo'),SECOND)])
        with self.assertRaisesRegex(RuntimeError,'câmera ou vídeo'):
            self.execute()
        self.assertNotIn(PHOTO_TAP,self.actions)
        self.assert_off()

    def test_no_second_roll_on_album_failure(self):
        self.screens.extend([COVER,COVER,COVER])
        with self.assertRaisesRegex(RuntimeError,'Recentes'): self.execute()
        self.assertEqual(self.actions.count(ROLL_TAP),1)
        self.assertNotIn(PHOTO_TAP,self.actions)
        self.assert_off()

    def test_confirm_caption_after_cover(self):
        self.screens.extend([COVER,PICKER,COVER,summary('outra legenda')])
        with self.assertRaisesRegex(RuntimeError,'divergente'): self.execute()
        self.assertNotIn('Prévia validada',self.log.getvalue())
        self.assert_off()

    def test_focus_loss_before_roll(self):
        self.screens.append(COVER)
        def lost(cmd):
            if ROLL_TAP in cmd: return 'MPFOCUS'
            return self.shell(cmd)
        self.phone.shell.side_effect=lost
        with self.assertRaisesRegex(RuntimeError,'sem foco'): self.execute()
        self.assertNotIn(ROLL_TAP,self.actions)
        self.assertNotIn(PHOTO_TAP,self.actions)
        self.assert_off()
