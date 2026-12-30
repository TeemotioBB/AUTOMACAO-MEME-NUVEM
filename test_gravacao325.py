"""Telas simuladas a partir da gravação de 28 s. Nenhum acesso à rede ou ao Android."""
import os
import unittest
from unittest.mock import patch

import instagram as ig
import main
import test_auto322 as auto
import test_reel31 as flow
import test_legenda32 as campos
from test_capa import HINT, TEXT, EDIT, COVER, PICKER, TICK, summary
from test_downloads import LIST
from test_player import SHORTCUT
from test_rolo323 import EDIT_TAP, ROLL_TAP, PHOTO_TAP
from test_tela import xml, node

TITLE=node('Novo reel',bounds='[56,61][151,93]')
DRAFT=node('Salvar rascunho',bounds='[10,651][155,684]')
SHARE=node('Compartilhar',bounds='[167,651][310,684]')
SETTINGS=[node('Marcar pessoas',bounds='[12,200][304,237]'),
          node('Adicionar localização',bounds='[12,239][304,276]'),
          node('Público',bounds='[12,475][304,515]')]
ROOT=node('','root','android.widget.FrameLayout','[0,0][322,740]')
INPUT='input tap 160 342'
CUSTOM='Quem faria isso? #memes'
MARK='M37338ba501'


def new_reel(field=HINT,kind='TextView',extra=''):
    return xml(ROOT,TITLE,EDIT,node(field,'caption','android.widget.'+kind,'[10,323][310,361]'),
               extra,DRAFT,SHARE)


def entry(value=TEXT,tick=TICK,extra='',field_id='caption'):
    field=node(value,field_id,'com.instagram.ui.CaptionEditText','[10,96][308,168]').replace(
        'enabled="true"','enabled="true" focused="true"')
    return xml(ROOT,TITLE,field,tick,*SETTINGS,extra)


def final(value=TEXT,*extra):
    # Minuto 00:25. A prévia da capa saiu da área visível. O rodapé reapareceu.
    return xml(ROOT,TITLE,node(value,'caption','android.widget.TextView','[10,96][308,168]'),
               *SETTINGS,*extra,DRAFT,SHARE)


def parse(page):
    return ig.parse_screen('X',page)


def recorded(text=TEXT):
    # 00:05 Novo reel, 00:09 capa, 00:12 álbum, 00:15 capa,
    # 00:17 Novo reel, 00:20 entrada, 00:22 texto, 00:26 rodapé.
    return [new_reel(),COVER,PICKER,COVER,new_reel(),entry(HINT),entry(text),final(text)]


class Preview(unittest.TestCase):
    ops=auto.AutoTests.ops
    shell=auto.AutoTests.shell
    run_preview=auto.AutoTests.execute

    def setUp(self):
        auto.AutoTests.setUp(self)
        self.probe=auto.HASH+'  -'
        os.environ.pop('ORDEM_REEL',None)
        self.screens.extend([auto.LIST,SHORTCUT,flow.DUP])

    def safe(self):
        self.assertNotIn(flow.SHARE,self.actions)
        self.assertNotIn('input tap 49 683',self.actions)
        self.assertNotIn('input keyevent 4',self.actions)
        self.assertIn('Desligamento confirmado',self.log.getvalue())
        self.assertNotIn(TEXT,self.log.getvalue())
        self.assertFalse(self.db.execute('SELECT 1 FROM fila').fetchone())
        self.drive.archive.assert_not_called()
        self.download.assert_not_called()
        self.model.assert_not_called()
        self.api.assert_not_called()

    def success(self,steps):
        self.screens.extend(steps)
        self.run_preview()
        self.assertIn('Prévia validada',self.log.getvalue())
        self.assertEqual(self.actions.count(flow.CHECK),2)
        self.assertFalse(self.screens)
        self.safe()

    def blocked(self,steps):
        self.screens.extend(steps)
        with self.assertRaises(RuntimeError): self.run_preview()
        self.assertNotIn('Prévia validada',self.log.getvalue())
        self.safe()

    def test_gravacao_e_legenda_railway(self):
        with patch.dict(os.environ,LEGENDA_REEL=CUSTOM):
            self.success(recorded(CUSTOM+' '+MARK))
        self.assertEqual(self.actions[-8:],[flow.NEXT_TAP,EDIT_TAP,ROLL_TAP,PHOTO_TAP,flow.CHECK,
            INPUT,"input text 'Quem%sfaria%sisso?%s#memes%sM37338ba501'",flow.CHECK])
        self.assertIn('legenda de LEGENDA_REEL',self.log.getvalue())
        self.assertNotIn(CUSTOM,self.log.getvalue())
        self.assertFalse(self.uploads)

    def test_log_do_menu_e_primeira_transferencia(self):
        self.probe='MPMISSING'
        menu=flow.menu
        apps=['Bluetooth','Mensagens','Quick Share']
        self.screens[3:4]=[menu.player_with_toolbar(full=True),menu.chooser(*apps,'Ver tudo'),
                           menu.chooser(*apps,'Drive','Messages','Feed','Stories'),
                           menu.player_with_toolbar('Compartilhar com Reels',full=True)]
        self.success(recorded())
        self.assertEqual(self.uploads,['uploadUrl','uploadFile'])
        self.assertEqual(self.actions.count(campos.TYPE),1)

    def test_edittext_and_named_tick(self):
        tick=node('Concluído, botão','action_bar_button_done','android.widget.Button','[277,61][309,93]')
        self.success(recorded()[:4]+[new_reel(kind='EditText'),entry(tick=tick),final()])
        self.assertEqual(self.actions.count(campos.TYPE),1)

    def test_delayed_reads_do_not_repeat_ticks(self):
        steps=recorded()
        self.success(steps[:4]+[COVER]+steps[4:-1]+[entry(),final()])
        self.assertEqual(self.actions.count(campos.TYPE),1)

    def test_retry_only_when_still_empty_and_stable(self):
        self.success([new_reel()]*2+recorded())
        self.assertEqual(self.actions.count(EDIT_TAP),2)
        self.assertEqual(self.actions.count(campos.TYPE),1)

    def test_still_novo_reel(self):
        self.blocked([new_reel()]*4)
        self.assertEqual(self.actions.count(EDIT_TAP),2)
        self.assertNotIn(INPUT,self.actions)
        self.assertNotIn(campos.TYPE,self.actions)

    def test_avoid_existing_draft(self):
        self.blocked([new_reel('Texto anterior',kind='EditText')])
        self.assertNotIn(EDIT_TAP,self.actions)

    def test_avoid_overwrite_after_cover(self):
        self.blocked(recorded()[:4]+[new_reel('Privado',kind='EditText')])
        self.assertNotIn(INPUT,self.actions)
        self.assertNotIn(campos.TYPE,self.actions)

    def test_no_cover_tick(self):
        self.blocked(recorded()[:3]+[new_reel()])
        self.assertNotIn(INPUT,self.actions)

    def test_no_caption_tick(self):
        self.blocked(recorded()[:6]+[entry(tick='')])
        self.assertEqual(self.actions.count(flow.CHECK),1)
        self.assertEqual(self.actions.count(campos.TYPE),1)

    def test_changed_before_caption_tick(self):
        self.blocked(recorded()[:6]+[entry('Texto errado')])
        self.assertEqual(self.actions.count(flow.CHECK),1)

    def test_changed_after_caption_tick(self):
        self.blocked(recorded()[:7]+[final('Texto errado')])
        self.assertEqual(self.actions.count(flow.CHECK),2)
        self.assertEqual(self.actions.count(campos.TYPE),1)

    def test_incomplete_footer(self):
        self.blocked(recorded()[:7]+[final().replace(DRAFT.encode(),b'')])

    def test_reject_empty_legend_before_phone(self):
        with patch.dict(os.environ,LEGENDA_REEL=''),self.assertRaisesRegex(RuntimeError,'LEGENDA_REEL'):
            self.run_preview()
        self.phone.call.assert_not_called()

    def test_invalid_order_before_phone(self):
        with patch.dict(os.environ,ORDEM_REEL='outra'),self.assertRaisesRegex(RuntimeError,'ORDEM_REEL'):
            self.run_preview()
        self.phone.call.assert_not_called()


class Checks(unittest.TestCase):
    def test_reject_conflicts_on_inline_tick(self):
        for page in [entry(tick=TICK.replace('resource-id=""','resource-id="share_button"')),
                     entry(tick=TICK.replace('enabled="true"','enabled="false"')),
                     entry(tick=TICK.replace('277,61','277,119').replace('309,93','309,151')),
                     entry(tick=TICK.replace('277,61','45,61').replace('309,93','78,93')),
                     entry(extra=SHARE),entry(extra=EDIT),entry(extra=node('Excluir',bounds='[277,61][309,93]')),
                     entry(extra=node('OK',bounds='[237,61][265,93]')),
                     entry(field_id='search_input')]:
            with self.subTest(page=page[:65]),self.assertRaises(RuntimeError):
                ig.caption_done(parse(page),TEXT,allow_inline=True)

    def test_final_rolled_needs_cover_and_context(self):
        with self.assertRaises(RuntimeError): ig.share_target(parse(final()),TEXT)
        self.assertEqual(ig.share_target(parse(final()),TEXT,cover_confirmed=True),(238,667))
        other=final().replace(SETTINGS[0].encode(),b'').replace(SETTINGS[1].encode(),b'')
        with self.assertRaises(RuntimeError): ig.share_target(parse(other),TEXT,cover_confirmed=True)

    def test_overlay_over_caption(self):
        overlay=node('Compartilhar reel','share_button',bounds='[132,322][203,348]')
        with self.assertRaises(RuntimeError):
            ig.blank_reel(parse(new_reel(extra=overlay)),TEXT)

    def test_stale_tick_on_final_screen(self):
        with self.assertRaisesRegex(RuntimeError,'ainda visível'):
            ig.share_target(parse(final(TEXT,TICK)),TEXT,cover_confirmed=True)

    def test_reject_displaced_caption_at_footer(self):
        bad=new_reel().replace(b'[10,323][310,361]',b'[167,651][310,684]')
        with self.assertRaises(RuntimeError): ig.blank_reel(parse(bad),TEXT)

    def test_no_reuse_of_caption_action_on_ordinary_form(self):
        with self.assertRaises(RuntimeError):
            ig.caption_done(parse(summary()),TEXT,allow_inline=True)


class PublicacaoSimulada(unittest.TestCase):
    ops=flow.ReelFlowTests.ops
    shell=flow.ReelFlowTests.shell
    post=flow.ReelFlowTests.post

    def setUp(self):
        flow.ReelFlowTests.setUp(self)
        flow.ReelFlowTests.live(self)
        os.environ.pop('ORDEM_REEL',None)
        self.enterContext(patch.dict(os.environ,IA_VISAO='NAO',IA_TELA='NAO'))
        self.screens.extend([LIST,SHORTCUT,flow.DUP])

    def test_share_only_after_second_check_and_confirm(self):
        self.screens.extend(recorded()+[final(),flow.NAV,flow.PROFILE,flow.POST_GRID,flow.POST])
        self.post()
        self.assertEqual(self.actions.count(flow.SHARE),1)
        self.assertEqual(self.actions.count(flow.CHECK),2)
        self.assertEqual(self.before,[('incerto',)])
        self.assertEqual(self.db.execute('SELECT estado FROM fila').fetchone(),('confirmado',))
        self.assertFalse(self.screens)
        self.model.assert_not_called()

    def test_no_share_if_caption_changes_in_last_read(self):
        self.screens.extend(recorded()+[final('Outra')])
        with self.assertRaises(RuntimeError): self.post()
        self.assertFalse(self.before)
        self.assertNotIn(flow.SHARE,self.actions)

    def test_missing_cover_tick_blocks_any_share(self):
        self.screens.extend(recorded()[:3]+[new_reel()])
        with self.assertRaises(RuntimeError): self.post()
        self.assertNotIn(flow.CHECK,self.actions)
        self.assertNotIn(flow.SHARE,self.actions)

    def test_lost_response_is_not_repeated(self):
        self.screens.extend(recorded()+[final()])
        self.lost=True
        with self.assertRaises(TimeoutError): self.post()
        main.run(self.db,self.drive,self.phone,flow.MODE,'2026-12-30')
        self.assertEqual(self.before,[('incerto',)])
        # O simulador perde a resposta antes de registrar a confirmação do toque.
        self.assertEqual(sum(flow.SHARE in c.args[0] for c in self.phone.shell.call_args_list),1)
        self.assertIn('Desligamento confirmado',self.log.getvalue())

    def test_same_screen_with_wrong_authorization(self):
        with patch.dict(os.environ,AUTORIZAR='NAO'),self.assertRaises(RuntimeError): self.post()
        self.phone.call.assert_not_called()
