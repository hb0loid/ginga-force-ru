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
NAME_FONT		= "J4EndingMonologueBody"
--PARTY_FONT		= "J4EndingCreditsRole"
--LICENCE_FONT	= "YuukiexTechnoTinyLt"

--------------------------------------------------------------------------------
wait(6.0)

addString(SMALL_STEP, [[ビリジアンの企みは阻止され、セブンティアの人々は救われた。]])
addString(SMALL_STEP, [[その後、ビリジアンの企ては人々の知るところとなり、]])
addString(SMALL_STEP, [[スペシアは監視任務に復帰、セブンティアは落ち着きを取り戻した。]])

--wait(LARGE_STEP)
addString(LARGE_STEP, [[セプトニウムエネルギーを目的に開発されてきた惑星セブンティアは、]])
addString(SMALL_STEP, [[今後の舵取りに頭を悩ますことになった。]])

wait(LARGE_STEP)
wait(LARGE_STEP)

addString(SMALL_STEP, [[ニーナとブラウン隊長も無事解放されたし、セラムやフアンは]])
addString(SMALL_STEP, [[またどさくさに紛れて自分の居場所に戻ったみたいだ。]])
addString(SMALL_STEP, [[ホントよくやるぜ！]])

wait(LARGE_STEP)
--wait(LARGE_STEP)

addString(SMALL_STEP, [[ティニーはあの才能が認められて、エンジニアになることに決めたん]])
addString(SMALL_STEP, [[だってさ。もっともガチガチのスペシアの監視付きだけどな。]])

wait(LARGE_STEP)
wait(LARGE_STEP)

-- 中央で停止する
local manual_item
local fix_pos_ratio = 0.525
local fix_duration_ratio = 0.300

manual_item = addString(SMALL_STEP, [[この後も俺とマーガレットの活躍は続くけど、それはまた別の話。]])
manual_item.PosRatio = fix_pos_ratio
manual_item.CustomDurationSec = ITEM_DURATION_IN_SEC * (fix_pos_ratio + fix_duration_ratio)
fix_pos_ratio = fix_pos_ratio - (SMALL_STEP / ITEM_DURATION_IN_SEC)

manual_item = addString(SMALL_STEP, [[じゃあまたどこかで、会おうぜ！]])
manual_item.PosRatio = fix_pos_ratio
manual_item.CustomDurationSec = ITEM_DURATION_IN_SEC * (fix_pos_ratio + fix_duration_ratio)

--------------------------------------------------------------------------------

-- テーブルのデータを元にシーケンスを作成
create_cinema_items()

-- ここまでを派生扱いにして編集禁止にする
cinema_sequence:ExtendsFromHere()


