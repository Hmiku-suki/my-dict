-- The (term, sense) primary key provides both exact and prefix lookups.
SELECT k.term, s.id, s.label, s.zh, s.pinyin, s.en, s.ipa, s.ja, s.kana
FROM lookup AS k JOIN senses AS s ON s.ordinal = k.sense
WHERE k.term >= ? AND k.term < ? || char(1114111)
ORDER BY k.term, k.sense
LIMIT 100
