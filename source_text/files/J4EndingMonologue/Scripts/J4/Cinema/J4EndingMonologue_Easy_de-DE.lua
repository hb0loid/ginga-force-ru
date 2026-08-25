-- エンディングモノローグ シーケンスの生成のスクリプト。
-- (CinemaEdit では編集しない)

local cinema_sequence = GetCinemaEngine():GetCinemaSequence()

-- inherited from BaseSequence
cinema_sequence.BaseSequenceName = _T([[..\..\J4\Cinema\J4EndingMonologue_Easy_Base.lua]])
GetCinemaEngine():RunBaseSequenceScript(cinema_sequence.BaseSequenceName)
GetCinemaEngine():RunBaseSequenceScript(_T([[..\..\J4\Cinema\J4EndingMonologue_Utils.lua]]))	-- Utils
cinema_sequence:ExtendsFromHere()

--cinema_sequence.SequenceTimeMode = SequenceTimeMode.Absolute
cinema_sequence.ScenarioName = _T([[]])


--CAPTION_FONT	= "YuukiexTechnoExtraLarge"
--GROUP_FONT		= "YuukiexTechnoSmallXltLoose"
--ROLE_FONT		= "J4EndingCreditsRole"
--CAST_ROLE_FONT	= "J4EndingCreditsRole"
NAME_FONT		= "J4EndingMonologueBody_Latin"
--PARTY_FONT		= "J4EndingCreditsRole"
--LICENCE_FONT	= "YuukiexTechnoTinyLt"

--------------------------------------------------------------------------------
wait(6.0)

addString(SMALL_STEP, [[Mit dem Scheitern von Viridians Verschwörung war das Volk von Septima gerettet.]])
addString(SMALL_STEP, [[Seine Pläne wurden später für die Menschen offensichtlich.]])
addString(SMALL_STEP, [[Specia wandte sich wieder ihren Überwachungsaufgaben zu]])
addString(SMALL_STEP, [[und der Frieden auf Septima wurde wiederhergestellt.]])

--wait(LARGE_STEP)
addString(LARGE_STEP, [[Septima war allein zur Gewinnung von Septonium-Energie erschlossen worden,]])
addString(SMALL_STEP, [[sodass der Planet nun einer ungewissen Zukunft entgegenblickte.]])

wait(LARGE_STEP)
wait(LARGE_STEP)

addString(SMALL_STEP, [[Captain Brown und Nina kamen unversehrt wieder auf freien Fuß, und in all der Verwirrung]])
addString(SMALL_STEP, [[gelang es offenbar auch Seram und Fuan zu ihren Siedlungen zurückzukehren.]])
addString(SMALL_STEP, [[]])

wait(LARGE_STEP)
--wait(LARGE_STEP)

addString(SMALL_STEP, [[Tinis geniale Fähigkeiten brachten ihr Anerkennung ein und sie begann ein neues Leben als Ingenieurin,]])
addString(SMALL_STEP, [[wenn auch unter strenger Überwachung durch Specia.]])

wait(LARGE_STEP)
wait(LARGE_STEP)

-- 中央で停止する
local manual_item
local fix_pos_ratio = 0.525
local fix_duration_ratio = 0.300

manual_item = addString(SMALL_STEP, [[Und dass Alex und ich weiter zusammenarbeiten, ist eine Geschichte für sich.]])
manual_item.PosRatio = fix_pos_ratio
manual_item.CustomDurationSec = ITEM_DURATION_IN_SEC * (fix_pos_ratio + fix_duration_ratio)
fix_pos_ratio = fix_pos_ratio - (SMALL_STEP / ITEM_DURATION_IN_SEC)

manual_item = addString(SMALL_STEP, [[Wie auch immer, bis zum nächsten Mal!]])
manual_item.PosRatio = fix_pos_ratio
manual_item.CustomDurationSec = ITEM_DURATION_IN_SEC * (fix_pos_ratio + fix_duration_ratio)

--------------------------------------------------------------------------------

-- テーブルのデータを元にシーケンスを作成
create_cinema_items()

-- ここまでを派生扱いにして編集禁止にする
cinema_sequence:ExtendsFromHere()


