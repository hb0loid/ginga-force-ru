-- エンディングモノローグ シーケンスの生成のスクリプト。
-- (CinemaEdit では編集しない)

local cinema_sequence = GetCinemaEngine():GetCinemaSequence()

-- inherited from BaseSequence
cinema_sequence.BaseSequenceName = _T([[..\..\J4\Cinema\J4EndingMonologue_Normal_Base.lua]])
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

addString(SMALL_STEP, [[Le plan de Viridian ayant été déjoué, le peuple de Septima était sauf.]])
addString(SMALL_STEP, [[Le complot avait été mis à jour,]])
addString(SMALL_STEP, [[Specia retournait à sa mission de contrôle et la paix était revenue.]])

--wait(LARGE_STEP)
addString(LARGE_STEP, [[Septima n'existait que pour la maîtrise du septonium.]])
addString(SMALL_STEP, [[L'avenir restait donc incertain.]])

wait(LARGE_STEP)
wait(LARGE_STEP)

addString(SMALL_STEP, [[Nina et le capitaine Lebrun furent libérés. Dans le chaos généralisé,]])
addString(SMALL_STEP, [[Seram et Fuan en profitèrent pour rentrer chez eux. Quel talent !]])
addString(SMALL_STEP, [[]])

wait(LARGE_STEP)
--wait(LARGE_STEP)

addString(SMALL_STEP, [[Le génie de Tini fut applaudi tant elle géra à merveille la situation,]])
addString(SMALL_STEP, [[et elle décida bientôt d'accepter un poste d'ingénieure.]])
addString(SMALL_STEP, [[... Même si Specia la suivait de près.]])

wait(LARGE_STEP)
wait(LARGE_STEP)

-- 中央で停止する
local manual_item
local fix_pos_ratio = 0.525
local fix_duration_ratio = 0.300

manual_item = addString(SMALL_STEP, [[Si Marguerite et moi travaillerons encore ensemble ? Nous verrons.]])
manual_item.PosRatio = fix_pos_ratio
manual_item.CustomDurationSec = ITEM_DURATION_IN_SEC * (fix_pos_ratio + fix_duration_ratio)
fix_pos_ratio = fix_pos_ratio - (SMALL_STEP / ITEM_DURATION_IN_SEC)

manual_item = addString(SMALL_STEP, [[Salut !]])
manual_item.PosRatio = fix_pos_ratio
manual_item.CustomDurationSec = ITEM_DURATION_IN_SEC * (fix_pos_ratio + fix_duration_ratio)

--------------------------------------------------------------------------------

-- テーブルのデータを元にシーケンスを作成
create_cinema_items()

-- ここまでを派生扱いにして編集禁止にする
cinema_sequence:ExtendsFromHere()


