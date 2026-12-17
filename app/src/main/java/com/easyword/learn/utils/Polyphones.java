package com.easyword.learn.utils;

import android.content.Context;

import java.io.BufferedReader;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

/**
 * 多音字基础表：姓氏、地名里的特殊读音。
 *
 * <p>只用于用户自己添加的字（{@link com.easyword.learn.utils.CustomText}），
 * 不改变内置 950 字的读音。表在 {@code assets/library/polyphones.tsv}，格式：</p>
 * <pre>
 * 单&lt;TAB&gt;shàn&lt;TAB&gt;姓氏
 * 六安&lt;TAB&gt;lù ān&lt;TAB&gt;地名
 * </pre>
 */
public final class Polyphones {

    /** 单字读音：只在“姓名”的第一个字（姓氏）上生效。 */
    private static final Map<String, String> SINGLE = new HashMap<>();
    /** 整词读音：词 → 每个字的音节（空格分隔）。 */
    private static final Map<String, String[]> WORDS = new HashMap<>();
    private static boolean loaded;

    private Polyphones() {
    }

    /** 加载多音字表（幂等）。 */
    public static synchronized void ensureLoaded(Context context) {
        if (loaded) {
            return;
        }
        try (InputStream in = context.getAssets().open("library/polyphones.tsv");
             BufferedReader reader = new BufferedReader(
                     new InputStreamReader(in, StandardCharsets.UTF_8))) {
            String line;
            while ((line = reader.readLine()) != null) {
                line = line.trim();
                if (line.isEmpty() || line.startsWith("#")) {
                    continue;
                }
                String[] parts = line.split("\t");
                if (parts.length < 2) {
                    continue;
                }
                String key = parts[0].trim();
                String[] syllables = parts[1].trim().split("\\s+");
                if (key.length() == 1) {
                    SINGLE.put(key, syllables[0]);
                } else if (syllables.length == key.length()) {
                    WORDS.put(key, syllables);
                }
            }
        } catch (Exception ignore) {
            // 表缺失时退化为只用字库默认读音，不影响其它功能
        }
        loaded = true;
    }

    /**
     * 在用户资料里给某个字挑一个读音。
     *
     * <p>规则：</p>
     * <ol>
     *   <li>“姓名”里排在第一个的字按姓氏读（单 shàn、解 xiè…）；</li>
     *   <li>资料内容里出现地名 / 专名整词时，按整词里这个位置读（六安 → lù ān）；</li>
     *   <li>都对不上返回 null，表示沿用字库默认读音。</li>
     * </ol>
     *
     * @param ch      要查的汉字
     * @param entries 用户填写的资料（名称 + 内容）
     */
    public static String readingFor(Context context, String ch, List<CustomText.Entry> entries) {
        if (ch == null || ch.isEmpty() || entries == null) {
            return null;
        }
        ensureLoaded(context);

        // 1. 姓氏：只在“姓名”这一项的第一个汉字上生效
        for (CustomText.Entry entry : entries) {
            if (entry == null || entry.label == null || !entry.label.contains("姓名")) {
                continue;
            }
            String value = entry.value == null ? "" : entry.value.trim();
            int first = firstHanIndex(value);
            if (first >= 0 && value.substring(first, first + 1).equals(ch)) {
                String reading = SINGLE.get(ch);
                if (reading != null) {
                    return reading;
                }
            }
        }

        // 2. 地名 / 专名整词：按这个字在词里的位置取音节
        for (CustomText.Entry entry : entries) {
            if (entry == null) {
                continue;
            }
            String text = (entry.value == null ? "" : entry.value)
                    + (entry.label == null ? "" : entry.label);
            for (Map.Entry<String, String[]> word : WORDS.entrySet()) {
                String key = word.getKey();
                String[] syllables = word.getValue();
                int pos = key.indexOf(ch);
                if (pos < 0 || pos >= syllables.length) {
                    continue;
                }
                if (text.contains(key)) {
                    return syllables[pos];
                }
            }
        }
        return null;
    }

    private static int firstHanIndex(String text) {
        for (int i = 0; i < text.length(); i++) {
            char c = text.charAt(i);
            if (c >= '\u4e00' && c <= '\u9fff') {
                return i;
            }
        }
        return -1;
    }
}
