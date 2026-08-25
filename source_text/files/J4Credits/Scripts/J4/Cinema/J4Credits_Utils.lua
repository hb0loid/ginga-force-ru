-- Staff Roll シーケンスの生成のスクリプト。
-- (CinemaEdit では編集しない)

local cinema_sequence = GetCinemaEngine():GetCinemaSequence()

local cinema_sequence_item
local cinema_keyframe

ALIGN = {
	CENTER = 1,
	LEFT = 2,
	SCREEN_LEFT = 3,
	ROLL_LEFT = 4,
	ROLL_RIGHT = 5,
}


local credits_table = {}

function secToTick(sec)
	return sec * 960	-- SequenceTimeMode::Absolute、タイムベース960固定
end

local tick = 0

function addString(step_tick, name, font, color, align)
	tick = tick + step_tick
	local item = {
		Tick = tick,
		Name = name,
		Font = font,
		Color = color,
		Align = align,
	}
	credits_table[#credits_table + 1] = item
	return item
end

function addImage(step_tick, image_name)
	tick = tick + step_tick
	local item = {
		Tick = tick,
		ImageName = image_name,
	}
	credits_table[#credits_table + 1] = item
	return item
end

function wait(step_tick)
	tick = tick + step_tick
end

--function set_time(sec)
--	tick = secToTick(sec)
--end

function set_tick(t)
	tick = t
end

-- 時間長の倍率: あらかじめ利用側で定義する
--DURATION_MULTIPLIER = 1.0

--ITEM_DURATION_IN_TICK = secToTick(10.000)
--ITEM_DURATION_IN_TICK = 960 * 4 * 8
ITEM_DURATION_IN_TICK = 960 * 4 * 8 * DURATION_MULTIPLIER

LARGE_STEP	= 960 * 3.20 * DURATION_MULTIPLIER
MEDIUM_STEP	= 960 * 2.00 * DURATION_MULTIPLIER
SMALL_STEP	= 960 * 1.35 * DURATION_MULTIPLIER
TINY_STEP	= 960 * 1.00 * DURATION_MULTIPLIER
NANO_STEP	= 960 * 0.75 * DURATION_MULTIPLIER

CAPTION_FONT	= "YuukiexTechnoExtraLarge"
GROUP_FONT		= "YuukiexTechnoSmallXltLoose"
ROLE_FONT		= "YuukiexTechnoSmallXltLoose"
CAST_ROLE_FONT	= "YuukiexTechnoSmallXltLoose"
NAME_FONT		= "YuukiexTechnoMediumItalicShadow"
PARTY_FONT		= "YuukiexTechnoSmall"
LICENCE_FONT	= "YuukiexTechnoTinyLt"

CAPTION_COLOR	= Color4f(1.00, 1.00, 1.00, 1.00)
GROUP_COLOR		= Color4f(1.00, 0.00, 0.00, 0.90)
ROLE_COLOR		= Color4f(1.00, 0.00, 0.00, 0.90)
CAST_ROLE_COLOR	= Color4f(1.00, 0.00, 0.00, 0.90)
NAME_COLOR		= Color4f(1.00, 1.00, 1.00, 1.00)
PARTY_COLOR		= Color4f(0.90, 0.90, 0.90, 0.70)
LICENCE_COLOR	= Color4f(1.00, 1.00, 1.00, 1.00)



function create_cinema_items()
	START_LAYER = 1
	LAYER_COUNT = 48

	for i = 1, #credits_table do
		local item = credits_table[i]
		local layer_index = i % LAYER_COUNT + START_LAYER;
		
		local duration_tick = ITEM_DURATION_IN_TICK
		if item.CustomDuration ~= nil then
			duration_tick = item.CustomDuration
		end
		
		local pos_ratio = 1.0
		if item.PosRatio ~= nil then
			pos_ratio = item.PosRatio
		end
		
		if item.Name ~= nil then
			-- Text を追加
			cinema_sequence_item = CCinemaTextCommand(layer_index, item.Tick, duration_tick)
			cinema_sequence_item.Name = _T(item.Name)
			cinema_sequence_item.LocalizationMode = CinemaTextLocalizationMode.Auto
			if item.Font ~= nil then
				cinema_sequence_item.FontName = _T(item.Font)
			else
				cinema_sequence_item.FontName = _T(NAME_FONT)
			end
			if item.Color ~= nil then
				cinema_sequence_item.Color = item.Color
			else
				cinema_sequence_item.Color = NAME_COLOR
			end
			cinema_sequence_item.BlendMode = CBrush.BC_BLEND
		elseif item.ImageName ~= nil then
			-- Image を追加
			cinema_sequence_item = CCinemaImageCommand(layer_index, item.Tick, duration_tick)
			cinema_sequence_item.Name = _T(item.ImageName)
			cinema_sequence_item.Color = Color4f(1.000000, 1.000000, 1.000000, 1.000000)
			cinema_sequence_item.BlendMode = CBrush.BC_BLEND
		end
		
		-- Text/Image 共通のパラメータ
		local LEFT_OFFSET = 400
		if (item.Align ~= nil) and (item.Align == ALIGN.LEFT) then
			cinema_sequence_item.Position = Point2f(960.000000-320.0, 1200.000000)
			cinema_sequence_item.Pivot = Point2f(0.000000, 0.500000)
		elseif (item.Align ~= nil) and (item.Align == ALIGN.SCREEN_LEFT) then
			cinema_sequence_item.Position = Point2f(400.000000, 1200.000000)
			cinema_sequence_item.Pivot = Point2f(0.000000, 0.500000)
		elseif (item.Align ~= nil) and (item.Align == ALIGN.ROLL_LEFT) then
			cinema_sequence_item.Position = Point2f(960.000000, 1200.000000)
			cinema_sequence_item.Pivot = Point2f(1.000000, 0.500000)
		elseif (item.Align ~= nil) and (item.Align == ALIGN.ROLL_RIGHT) then
			cinema_sequence_item.Position = Point2f(960.000000, 1200.000000)
			cinema_sequence_item.Pivot = Point2f(0.000000, 0.500000)
		else
			cinema_sequence_item.Position = Point2f(960.000000, 1200.000000)
			cinema_sequence_item.Pivot = Point2f(0.500000, 0.500000)
		end
		cinema_sequence_item.Position = Point2f(cinema_sequence_item.Position.x + LEFT_OFFSET, cinema_sequence_item.Position.y)
		
		cinema_keyframe = CCinemaPositionKeyframe(0, 0)
		cinema_keyframe.Position = Point2f(0.000000, 0.000000)
		cinema_keyframe.TweenEnabled = true
		cinema_keyframe.Easing = 1.000000
		cinema_sequence_item:Add(cinema_keyframe)
		
		cinema_keyframe = CCinemaPositionKeyframe(0, ITEM_DURATION_IN_TICK * pos_ratio)
		cinema_keyframe.Position = Point2f(0.000000, -1280.000000 * pos_ratio)
		cinema_keyframe.TweenEnabled = true
		cinema_keyframe.Easing = 1.000000
		cinema_sequence_item:Add(cinema_keyframe)
		cinema_sequence:Add(cinema_sequence_item)
	end
end


