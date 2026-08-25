-- Staff Roll シーケンスの生成のスクリプト。
-- (CinemaEdit では編集しない)

local cinema_sequence = GetCinemaEngine():GetCinemaSequence()

-- 時間長の倍率
DURATION_MULTIPLIER = (6.0 / 8)

-- inherited from BaseSequence
GetCinemaEngine():RunBaseSequenceScript(_T([[..\..\J4\Cinema\J4Credits_Base_en-US.lua]]))
GetCinemaEngine():RunBaseSequenceScript(_T([[..\..\J4\Cinema\J4Credits_Utils.lua]]))
cinema_sequence:ExtendsFromHere()

--cinema_sequence.SequenceTimeMode = SequenceTimeMode.Absolute
cinema_sequence.ScenarioName = _T([[]])
cinema_sequence.BaseSequenceName = _T([[..\..\J4\Cinema\J4Credits_Base_en.lua]])


--CAPTION_FONT	= "YuukiexTechnoExtraLarge"
--GROUP_FONT		= "YuukiexTechnoSmallXltLoose"
ROLE_FONT		= "J4EndingCreditsRole"
CAST_ROLE_FONT	= "J4EndingCreditsRole"
NAME_FONT		= "J4EndingCreditsBody"
PARTY_FONT		= "J4EndingCreditsRole"
--LICENCE_FONT	= "YuukiexTechnoTinyLt"

ROLE_COLOR		= Color4f(1.00, 1.00, 1.00, 1.00)


--------------------------------------------------------------------------------

wait(LARGE_STEP * 2)

--addString(SMALL_STEP, "GINGA FORCE", CAPTION_FONT, CAPTION_COLOR)
--addString(SMALL_STEP, "STAFF CREDITS", GROUP_FONT, GROUP_COLOR)

wait(MEDIUM_STEP)

GetCinemaEngine():RunBaseSequenceScript(_T([[..\..\J4\Cinema\J4Credits_Cast_en-US.lua]]))

wait(MEDIUM_STEP)


addString(LARGE_STEP, [[2020 Version - Director]], ROLE_FONT, ROLE_COLOR)
addString(SMALL_STEP, "Mach")

addString(LARGE_STEP, [[2020 Version - Main Programmer]], ROLE_FONT, ROLE_COLOR)
addString(SMALL_STEP, "M-KAI")

addString(LARGE_STEP, [[2020 Version - Programmer]], ROLE_FONT, ROLE_COLOR)
addString(SMALL_STEP, "Yuuki Yonezawa")

addString(LARGE_STEP, [[2020 Version - Art Director]], ROLE_FONT, ROLE_COLOR)
addString(SMALL_STEP, "Hoshi-iro-enpitu")

wait(MEDIUM_STEP)


GetCinemaEngine():RunBaseSequenceScript(_T([[..\..\J4\Cinema\J4Credits_Main_en-US.lua]]))

GetCinemaEngine():RunBaseSequenceScript(_T([[..\..\J4\Cinema\J4Credits_RSGStaff_en-US.lua]]))

--set_tick(960 * 4 * 54.1)	-- 固定のtickから開始
set_tick(960 * 4 * 53.6)	-- 固定のtickから開始
GetCinemaEngine():RunBaseSequenceScript(_T([[..\..\J4\Cinema\J4Credits_Presented_World_en-US.lua]]))


--------------------------------------------------------------------------------

-- テーブルのデータを元にシーケンスを作成
create_cinema_items()

-- ここまでを派生扱いにして編集禁止にする
cinema_sequence:ExtendsFromHere()


