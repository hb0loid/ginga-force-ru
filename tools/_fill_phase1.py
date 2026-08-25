"""One-shot: fill the phase-1 UI sheet with the Russian translation.

Kept in tools/ so the sheet can be regenerated deterministically rather than
hand-edited. Re-running is safe: it only rewrites ru_json/note columns.
"""
import csv, json, os, sys

sys.stdout.reconfigure(encoding='utf-8')

# "[PLAY~TIME]%3d:%02d'%02d"%02d " -- built by parts to keep both quote
# characters unambiguous in source.
PLAYTIME = '[ВРЕМЯ~ИГРЫ]%3d:%02d' + "'" + '%02d' + '"' + '%02d '

RU = {
    # --- main menu -------------------------------------------------------
    "TopMenuForm.TitleLabel.Caption": "ГЛАВНОЕ МЕНЮ",
    "TopMenuForm.StoryModeButton.Caption": "СЮЖЕТ",
    "TopMenuForm.StoryModeButton.HintText": "Начать сюжетный режим.",
    "TopMenuForm.ArcadeModeButton.Caption": "НА РЕКОРД",
    "TopMenuForm.ArcadeModeButton.HintText": "Начать игру на рекорд.",
    "TopMenuForm.GalleryButton.Caption": "ГАЛЕРЕЯ",
    "TopMenuForm.GalleryButton.HintText": "Открыть галерею.",
    "TopMenuForm.OptionsButton.Caption": "НАСТРОЙКИ",
    "TopMenuForm.OptionsButton.HintText": "Изменить настройки.",
    "TopMenuForm.AchievementsButton.Caption": "ДОСТИЖЕНИЯ",
    "TopMenuForm.AchievementsButton.HintText": "Посмотреть достижения.",
    "TopMenuForm.MarketplaceButton.Caption": "МАГАЗИН STEAM",
    "TopMenuForm.MarketplaceButton.HintText": "Открыть страницу игры в Steam.",
    "TopMenuForm.ExitButton.Caption": "ВЫХОД",
    "TopMenuForm.ExitButton.HintText": "Выйти из игры.",
    "TopMenuForm.GalleryNewLabel.Caption": "Новое!",

    # --- data load -------------------------------------------------------
    "DataLoadForm.Title.Caption": "ЗАГРУЗКА",
    "DataLoadForm.ListBox.HintText": "Выберите сохранение для загрузки.",
    "DataLoadForm_Date": "[ДАТА] ",
    "DataLoadForm_PlayTime": PLAYTIME,
    "DataLoadForm_TotalScore": "[ОБЩИЙ~СЧЁТ]%12.0f",

    # --- options: tabs and titles ---------------------------------------
    "OptionsForm.Title.Caption": "НАСТРОЙКИ",
    "OptionsForm.Label11.Caption": "ЭКРАН",
    "OptionsForm.Label13.Caption": "КАЧЕСТВО ГРАФИКИ",
    "OptionsForm.Label8.Caption": "ИНТЕРФЕЙС",
    "OptionsForm.Label7.Caption": "ЗВУК",
    "OptionsForm.Label6.Caption": "УПРАВЛЕНИЕ",
    "OptionsForm.Label17.Caption": "УПРАВЛЕНИЕ (МЕНЮ)",
    "OptionsForm.Label16.Caption": "КЛАВИАТУРА",
    "OptionsForm.Label9.Caption": "Назначение кнопок",

    # --- options: left-hand buttons -------------------------------------
    "OptionsForm.DisplayButton.Caption": "ЭКРАН",
    "OptionsForm.DisplayButton.HintText": "Изменить настройки экрана.",
    "OptionsForm.GraphicsButton.Caption": "КАЧЕСТВО ГРАФИКИ",
    "OptionsForm.GraphicsButton.HintText": "Настроить графику.",
    "OptionsForm.ScreenButton.Caption": "ИНТЕРФЕЙС",
    "OptionsForm.ScreenButton.HintText": "Настроить элементы, отображаемые на экране.",
    "OptionsForm.SoundButton.Caption": "ЗВУК",
    "OptionsForm.SoundButton.HintText": "Настроить звук.",
    "OptionsForm.ControllerButton.Caption": "УПРАВЛЕНИЕ",
    "OptionsForm.ControllerButton.HintText": "Изменить назначение кнопок.",
    "OptionsForm.ControllerMenuButton.Caption": "УПРАВЛЕНИЕ (МЕНЮ)",
    "OptionsForm.ControllerMenuButton.HintText": "Изменить назначение кнопок для навигации по меню.",
    "OptionsForm.KeyboardButton.Caption": "КЛАВИАТУРА",
    "OptionsForm.KeyboardButton.HintText": "Изменить назначение клавиш.",
    "OptionsForm.StorageButton.Caption": "ВЫБОР ХРАНИЛИЩА",
    "OptionsForm.StorageButton.HintText": "Выбрать используемое хранилище.",

    # --- options: display / graphics ------------------------------------
    "OptionsForm.ResolutionLabel.Caption": "РАЗРЕШЕНИЕ",
    "OptionsForm.ResolutionLabel.HintText": "Выбрать разрешение экрана.",
    "OptionsForm.FullscreenLabel.Caption": "РЕЖИМ ЭКРАНА",
    "OptionsForm.FullscreenLabel.HintText": "Выбрать полноэкранный или оконный режим.",
    "OptionsForm.VsyncLabel.Caption": "V-SYNC",
    "OptionsForm.VsyncLabel.HintText": "Настроить вертикальную синхронизацию.",
    "OptionsForm.MSAALabel.Caption": "MSAA",
    "OptionsForm.MSAALabel.HintText": "Настроить сглаживание.",
    "OptionsForm.FXAALabel.Caption": "FXAA",
    "OptionsForm.FXAALabel.HintText": "Настроить сглаживание (FXAA).",
    "OptionsForm.Label3.Caption": "АНИЗ. ФИЛЬТР",
    "OptionsForm.Label3.HintText": "Настроить анизотропную фильтрацию текстур.",
    "OptionsForm.ShadowLabel.Caption": "ТЕНИ",
    "OptionsForm.ShadowLabel.HintText": "Включить или выключить тени.",
    "OptionsForm.PostProcessLabel.Caption": "ПОСТОБРАБОТКА",
    "OptionsForm.PostProcessLabel.HintText": "Включить или выключить постобработку.",
    "OptionsForm.DepthOfFieldLabel.Caption": "ГЛУБИНА РЕЗКОСТИ",
    "OptionsForm.DepthOfFieldLabel.HintText": "Изменить глубину резкости.",

    # --- options: screen / sound ----------------------------------------
    "OptionsForm.Label2.Caption": "ЯРКОСТЬ БОКОВЫХ ПАНЕЛЕЙ",
    "OptionsForm.Label2.HintText": "Настроить яркость боковых панелей.",
    "OptionsForm.SubtitlesLabel.Caption": "СУБТИТРЫ",
    "OptionsForm.SubtitlesLabel.HintText": "Включить или выключить субтитры.",
    "OptionsForm.Label1.Caption": "ГРОМКОСТЬ ГОЛОСА",
    "OptionsForm.Label1.HintText": "Настроить громкость голоса.",
    "OptionsForm.Label4.Caption": "ГРОМКОСТЬ ЭФФЕКТОВ",
    "OptionsForm.Label4.HintText": "Настроить громкость звуковых эффектов.",
    "OptionsForm.MusicVolumeLabel.Caption": "ГРОМКОСТЬ МУЗЫКИ",
    "OptionsForm.MusicVolumeLabel.HintText": "Настроить громкость музыки.",
    "OptionsForm.Label5.Caption": "ВИБРАЦИЯ",
    "OptionsForm.Label5.HintText": "Настроить вибрацию.",

    # --- options: controller bindings -----------------------------------
    "OptionsForm.MainWeaponLabel.Caption": "ОСНОВНОЕ ОРУЖИЕ",
    "OptionsForm.MainWeaponLabel.HintText": "Изменить кнопку основного оружия.",
    "OptionsForm.SubWeaponLabel.Caption": "ДОП. ОРУЖИЕ",
    "OptionsForm.SubWeaponLabel.HintText": "Изменить кнопку дополнительного оружия.",
    "OptionsForm.SpecialWeaponLabel.Caption": "СПЕЦОРУЖИЕ",
    "OptionsForm.SpecialWeaponLabel.HintText": "Изменить кнопку спецоружия.",
    "OptionsForm.SpeedChangeLabel.Caption": "СМЕНА СКОРОСТИ",
    "OptionsForm.SpeedChangeLabel.HintText": "Изменить кнопку смены скорости.",
    "OptionsForm.ReplayLabel.Caption": "ПОВТОР",
    "OptionsForm.ReplayLabel.HintText": "Изменить кнопку повтора.",
    "OptionsForm.OkLabel.Caption": "ВВОД",
    "OptionsForm.OkLabel.HintText": "Изменить кнопку подтверждения.",
    "OptionsForm.CancelLabel.Caption": "НАЗАД",
    "OptionsForm.CancelLabel.HintText": "Изменить кнопку возврата.",
    "OptionsForm.DeleteLabel.Caption": "УДАЛИТЬ",
    "OptionsForm.DeleteLabel.HintText": "Изменить кнопку удаления.",

    # --- options: keyboard bindings -------------------------------------
    "OptionsForm.KeyMainWeaponLabel.Caption": "ОСНОВНОЕ ОРУЖИЕ",
    "OptionsForm.KeyMainWeaponLabel.HintText": "Изменить клавишу основного оружия.",
    "OptionsForm.KeySubweaponLabel.Caption": "ДОП. ОРУЖИЕ",
    "OptionsForm.KeySubweaponLabel.HintText": "Изменить клавишу дополнительного оружия.",
    "OptionsForm.KeySpecialWeaponLabel.Caption": "СПЕЦОРУЖИЕ",
    "OptionsForm.KeySpecialWeaponLabel.HintText": "Изменить клавишу спецоружия.",
    "OptionsForm.KeySpeedChangeLabel.Caption": "СМЕНА СКОРОСТИ",
    "OptionsForm.KeySpeedChangeLabel.HintText": "Изменить клавишу смены скорости.",

    # --- options: shared buttons ----------------------------------------
    "OptionsForm.ControllerDefaultButton.Caption": "ЗАГРУЗИТЬ НАБОР",
    "OptionsForm.ControllerDefaultButton.HintText": "Загрузка наборов. Выбирайте левой или правой кнопкой.",
    "OptionsForm.ControllerExitButton.Caption": "ВЫХОД",
    "OptionsForm.ControllerExitButton.HintText": "Выйти из настроек.",
    "OptionsForm.ControllerMenuExitButton.Caption": "ВЫХОД",
    "OptionsForm.ControllerMenuExitButton.HintText": "Выйти из настроек.",
    "OptionsForm.KeyboardExitButton.Caption": "ВЫХОД",
    "OptionsForm.KeyboardExitButton.HintText": "Выйти из настройки клавиатуры.",
    "OptionsForm.DisplaySettingsApplyButton.Caption": "ПРИМЕНИТЬ",
    "OptionsForm.DisplaySettingsApplyButton.HintText": "Применить выбранные настройки.",
    "OptionsForm.ScreenDefaultButton.Caption": "ПО УМОЛЧАНИЮ",
    "OptionsForm.ScreenDefaultButton.HintText": "Вернуть настройки к значениям по умолчанию.",
    "OptionsForm.SoundDefaultButton.Caption": "ПО УМОЛЧАНИЮ",
    "OptionsForm.SoundDefaultButton.HintText": "Вернуть настройки к значениям по умолчанию.",
    "OptionsForm.GraphicsQualityDefaultButton.Caption": "ПО УМОЛЧАНИЮ",
    "OptionsForm.GraphicsQualityDefaultButton.HintText": "Вернуть настройки к значениям по умолчанию.",
    "OptionsForm.ControllerMenuDefaultButton.Caption": "ПО УМОЛЧАНИЮ",
    "OptionsForm.ControllerMenuDefaultButton.HintText": "Вернуть настройки к значениям по умолчанию.",
    "OptionsForm.KeyboardDefaultButton.Caption": "ПО УМОЛЧАНИЮ",
    "OptionsForm.KeyboardDefaultButton.HintText": "Вернуть настройки к значениям по умолчанию.",

    # --- shared values ---------------------------------------------------
    "On": "ВКЛ",
    "Off": "ВЫКЛ",
    "FullScreen": "Во весь экран",
    "Windowed": "В окне",
}

NOTE = {
    "DataLoadForm_PlayTime": "printf specifiers and ~ preserved",
    "DataLoadForm_TotalScore": "printf specifier and ~ preserved",
    "OptionsForm.Label5.FontName": "font id - must NOT be translated",
    "OptionsForm.Label4.FontName": "font id - must NOT be translated",
    "DataLoadForm_Debug_UnlockAll": "debug-only string - left in English",
    "OptionsForm.VsyncLabel.Caption": "kept Latin: established term",
    "OptionsForm.MSAALabel.Caption": "kept Latin: established term",
    "OptionsForm.FXAALabel.Caption": "kept Latin: established term",
}

SHEET = os.path.join('translations', 'ru', 'ui_phase1.tsv')

rows = list(csv.DictReader(open(SHEET, encoding='utf-8'), delimiter='\t'))
filled = 0
for r in rows:
    k = r['key']
    if k in RU:
        r['ru_json'] = json.dumps(RU[k], ensure_ascii=False)
        filled += 1
    r['note'] = NOTE.get(k, r.get('note') or '')

with open(SHEET, 'w', encoding='utf-8', newline='') as f:
    w = csv.DictWriter(f, fieldnames=['key', 'en_json', 'ru_json', 'note'],
                       delimiter='\t', lineterminator='\n')
    w.writeheader()
    w.writerows(rows)

blank = [r['key'] for r in rows if not (r['ru_json'] or '').strip()]
unknown = sorted(set(RU) - {r['key'] for r in rows})
print('filled %d of %d rows' % (filled, len(rows)))
print('deliberately blank (%d): %s' % (len(blank), blank))
if unknown:
    print('WARNING: translation keys not present in the sheet: %s' % unknown)
