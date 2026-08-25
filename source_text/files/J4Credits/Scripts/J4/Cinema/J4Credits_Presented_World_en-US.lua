
-- 中央で停止する
local manual_item
--local fix_pos_ratio = 0.575
local fix_pos_ratio = 0.650
local fix_duration_ratio = 0.480

--set_tick(960 * 4 * 53)	-- 固定のtickから開始

manual_item = addString(MEDIUM_STEP, "Presented by", ROLE_FONT, ROLE_COLOR)
manual_item.PosRatio = fix_pos_ratio
manual_item.CustomDuration = ITEM_DURATION_IN_TICK / DURATION_MULTIPLIER * (fix_pos_ratio + fix_duration_ratio)

fix_pos_ratio = fix_pos_ratio - (MEDIUM_STEP / ITEM_DURATION_IN_TICK)
manual_item = addString(MEDIUM_STEP, "Qute Corporation")
manual_item.PosRatio = fix_pos_ratio
manual_item.CustomDuration = ITEM_DURATION_IN_TICK / DURATION_MULTIPLIER * (fix_pos_ratio + fix_duration_ratio)

fix_pos_ratio = fix_pos_ratio - (MEDIUM_STEP / ITEM_DURATION_IN_TICK)
manual_item = addString(MEDIUM_STEP, "Ginga Force project")
manual_item.PosRatio = fix_pos_ratio
manual_item.CustomDuration = ITEM_DURATION_IN_TICK / DURATION_MULTIPLIER * (fix_pos_ratio + fix_duration_ratio)

fix_pos_ratio = fix_pos_ratio - (MEDIUM_STEP*2 / ITEM_DURATION_IN_TICK)
manual_item = addString(MEDIUM_STEP*2, "Published by", ROLE_FONT, ROLE_COLOR)
manual_item.PosRatio = fix_pos_ratio
manual_item.CustomDuration = ITEM_DURATION_IN_TICK / DURATION_MULTIPLIER * (fix_pos_ratio + fix_duration_ratio)

fix_pos_ratio = fix_pos_ratio - (MEDIUM_STEP / ITEM_DURATION_IN_TICK)
manual_item = addString(MEDIUM_STEP, "Rising Star Games Ltd.")
manual_item.PosRatio = fix_pos_ratio
manual_item.CustomDuration = ITEM_DURATION_IN_TICK / DURATION_MULTIPLIER * (fix_pos_ratio + fix_duration_ratio)

