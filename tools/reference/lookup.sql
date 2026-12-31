SELECT s.id, s.label, s.zh, s.pinyin, s.en, s.ipa, s.ja, s.kana
FROM lookup AS k JOIN senses AS s ON s.ordinal = k.sense
WHERE k.term = ?1
ORDER BY k.sense
