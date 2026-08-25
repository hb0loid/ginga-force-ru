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

addString(SMALL_STEP, [[With Viridian’s plot put to an end, the people of Seventh Tier were saved.]])
addString(SMALL_STEP, [[His plans would later become evident to the people,]])
addString(SMALL_STEP, [[Specia returned to her monitoring duties, and peace was restored to Seventh Tier.]])

--wait(LARGE_STEP)
addString(LARGE_STEP, [[Seventh Tier had been developed for the express purpose of harnessing septonium energy,]])
addString(SMALL_STEP, [[and the planet could now only wait to see what the future held.]])

wait(LARGE_STEP)
wait(LARGE_STEP)

addString(SMALL_STEP, [[Captain Brown and Nina were released safely, and in all of the confusion,]])
addString(SMALL_STEP, [[Seram and Fuan were apparently able to make it back to their homesteads as well.]])
addString(SMALL_STEP, [[]])

wait(LARGE_STEP)
--wait(LARGE_STEP)

addString(SMALL_STEP, [[Tini’s genius in handling the situation was recognized, and she began her life anew as an engineer.]])
addString(SMALL_STEP, [[... Though she would be tightly monitored by Specia.]])

wait(LARGE_STEP)
wait(LARGE_STEP)

-- 中央で停止する
local manual_item
local fix_pos_ratio = 0.525
local fix_duration_ratio = 0.300

manual_item = addString(SMALL_STEP, [[And though Alex and I continue to keep working together, that’s a story for another day.]])
manual_item.PosRatio = fix_pos_ratio
manual_item.CustomDurationSec = ITEM_DURATION_IN_SEC * (fix_pos_ratio + fix_duration_ratio)
fix_pos_ratio = fix_pos_ratio - (SMALL_STEP / ITEM_DURATION_IN_SEC)

manual_item = addString(SMALL_STEP, [[Anyway, until we meet again...]])
manual_item.PosRatio = fix_pos_ratio
manual_item.CustomDurationSec = ITEM_DURATION_IN_SEC * (fix_pos_ratio + fix_duration_ratio)

--------------------------------------------------------------------------------

-- テーブルのデータを元にシーケンスを作成
create_cinema_items()

-- ここまでを派生扱いにして編集禁止にする
cinema_sequence:ExtendsFromHere()


