package com.easyword.learn.utils.speech;

import android.content.Context;
import android.util.Log;

import com.easyword.learn.utils.PinyinHelper;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.util.HashMap;
import java.util.Map;

/**
 * 预置音频索引：{@code assets/audio/manifest.json}。
 *
 * <p>按“文字 + 带调拼音”命中；多音字（单 dān / 单 shàn）靠拼音区分。
 * 索引不存在或解析失败时返回 null，调用方自动回退系统 TTS。</p>
 */
public final class AudioManifest {

    public static final class Item {
        public final String text;
        public final String pinyin;
        public final String asset;
        public final String variant;
        public final int durationMs;

        Item(String text, String pinyin, String asset, String variant, int durationMs) {
            this.text = text;
            this.pinyin = pinyin;
            this.asset = asset;
            this.variant = variant;
            this.durationMs = durationMs;
        }
    }

    private final Context appContext;
    private final Map<String, Item> exact = new HashMap<>();
    private final Map<String, Item> toneless = new HashMap<>();
    private final Map<String, Item> byText = new HashMap<>();
    private boolean loaded;

    public AudioManifest(Context context) {
        this.appContext = context.getApplicationContext();
    }

    /**
     * 查找预置音频。
     *
     * @param text   原文
     * @param pinyin 带调拼音；null / 空表示不区分读音
     */
    public Item find(String text, String pinyin) {
        if (text == null || text.isEmpty()) {
            return null;
        }
        ensureLoaded();
        String py = pinyin == null ? "" : pinyin.trim();
        Item item = exact.get(text + "|" + py);
        if (item != null) {
            return item;
        }
        if (!py.isEmpty()) {
            item = toneless.get(text + "|" + PinyinHelper.stripTone(py));
            if (item != null) {
                return item;
            }
            // 有明确拼音但没对应变体时不要拿别的读音凑数，交给 TTS
            return null;
        }
        return byText.get(text);
    }

    private synchronized void ensureLoaded() {
        if (loaded) {
            return;
        }
        loaded = true;
        try (InputStream in = appContext.getAssets().open("audio/manifest.json")) {
            ByteArrayOutputStream out = new ByteArrayOutputStream();
            byte[] buffer = new byte[8192];
            int read;
            while ((read = in.read(buffer)) != -1) {
                out.write(buffer, 0, read);
            }
            JSONObject root = new JSONObject(new String(out.toByteArray(), StandardCharsets.UTF_8));
            JSONArray items = root.optJSONArray("items");
            if (items == null) {
                return;
            }
            for (int i = 0; i < items.length(); i++) {
                JSONObject obj = items.optJSONObject(i);
                if (obj == null) {
                    continue;
                }
                String text = obj.optString("text", "");
                String pinyin = obj.optString("pinyin", "");
                String asset = obj.optString("asset", "");
                if (text.isEmpty() || asset.isEmpty()) {
                    continue;
                }
                String variant = obj.optString("variant", "default");
                Item item = new Item(text, pinyin, asset, variant,
                        obj.optInt("duration_ms", 0));
                exact.put(text + "|" + pinyin, item);
                if (!pinyin.isEmpty()) {
                    toneless.put(text + "|" + PinyinHelper.stripTone(pinyin), item);
                }
                // 默认读音优先，保证“不带拼音”的请求也能命中
                if ("default".equals(variant) || !byText.containsKey(text)) {
                    byText.put(text, item);
                }
            }
        } catch (Exception e) {
            Log.w("AudioManifest", "读取 audio/manifest.json 失败，回退系统 TTS", e);
        }
    }
}
