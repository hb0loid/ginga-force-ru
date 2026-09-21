-- Staff Roll sequence generation script.
-- Working Russian copy: source_text remains the immutable original.

local cinema_sequence = GetCinemaEngine():GetCinemaSequence()

DURATION_MULTIPLIER = (6.0 / 8)

GetCinemaEngine():RunBaseSequenceScript(_T([[..\..\J4\Cinema\J4Credits_Base_en-US.lua]]))
GetCinemaEngine():RunBaseSequenceScript(_T([[..\..\J4\Cinema\J4Credits_Utils.lua]]))
cinema_sequence:ExtendsFromHere()

cinema_sequence.ScenarioName = _T([[]])
cinema_sequence.BaseSequenceName = _T([[..\..\J4\Cinema\J4Credits_Base_en.lua]])


-- The edited J4EndingCreditsBody project owns the Cyrillic credits glyphs.
-- Keep every translated credits field on that atlas across rebuilds.
ROLE_FONT       = "J4EndingCreditsBody"
CAST_ROLE_FONT  = "J4EndingCreditsBody"
NAME_FONT       = "J4EndingCreditsBody"
PARTY_FONT      = "J4EndingCreditsBody"

ROLE_COLOR      = Color4f(1.00, 1.00, 1.00, 1.00)


--------------------------------------------------------------------------------

wait(LARGE_STEP * 2)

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

set_tick(960 * 4 * 53.6)
GetCinemaEngine():RunBaseSequenceScript(_T([[..\..\J4\Cinema\J4Credits_Presented_World_en-US.lua]]))


--------------------------------------------------------------------------------

create_cinema_items()

cinema_sequence:ExtendsFromHere()
