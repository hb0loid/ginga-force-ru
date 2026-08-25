-- エンディングモノローグ シーケンスの生成のスクリプト。
-- (CinemaEdit では編集しない)

local cinema_sequence = GetCinemaEngine():GetCinemaSequence()

-- inherited from BaseSequence
cinema_sequence.BaseSequenceName = _T([[..\..\J4\Cinema\J4EndingMonologue_Hard_Base.lua]])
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

addString(SMALL_STEP, [[Когда заговор Виридиана был остановлен, жители Седьмого Яруса были спасены.]])
addString(SMALL_STEP, [[Позже его планы стали известны людям,]])
addString(SMALL_STEP, [[Спесия вернулась к наблюдению, и на Седьмой Ярус вернулся мир.]])

--wait(LARGE_STEP)
addString(LARGE_STEP, [[Седьмой Ярус создавался специально для добычи энергии септония,]])
addString(SMALL_STEP, [[и теперь планете оставалось лишь ждать, что принесет будущее.]])

wait(LARGE_STEP)
wait(LARGE_STEP)

addString(SMALL_STEP, [[]])
addString(SMALL_STEP, [[]])
addString(SMALL_STEP, [[Капитана Брауна и меня освободили без происшествий.]])

wait(LARGE_STEP)
--wait(LARGE_STEP)

addString(SMALL_STEP, [[Алекс и Маргарет почти не говорят о недавних событиях,]])
addString(SMALL_STEP, [[но они, без сомнения, герои всего Седьмого Яруса.]])

wait(LARGE_STEP)
wait(LARGE_STEP)

-- 中央で停止する
local manual_item
local fix_pos_ratio = 0.525
local fix_duration_ratio = 0.300

manual_item = addString(SMALL_STEP, [[Хотя я намерена и дальше идти этим путем, это уже история для другого дня.]])
manual_item.PosRatio = fix_pos_ratio
manual_item.CustomDurationSec = ITEM_DURATION_IN_SEC * (fix_pos_ratio + fix_duration_ratio)
fix_pos_ratio = fix_pos_ratio - (SMALL_STEP / ITEM_DURATION_IN_SEC)

manual_item = addString(SMALL_STEP, [[Что ж, до того дня, когда мы снова встретимся!]])
manual_item.PosRatio = fix_pos_ratio
manual_item.CustomDurationSec = ITEM_DURATION_IN_SEC * (fix_pos_ratio + fix_duration_ratio)

--------------------------------------------------------------------------------

-- テーブルのデータを元にシーケンスを作成
create_cinema_items()

-- ここまでを派生扱いにして編集禁止にする
cinema_sequence:ExtendsFromHere()


