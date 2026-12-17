package com.easyword.learn.utils.speech;

/**
 * 一次朗读请求。
 *
 * <p>把“读什么”和“怎么读”分开：卡片、词组、整句、界面提示都走同一种请求，
 * 由 {@link SpeechRouter} 决定用预置音频还是系统 TTS。</p>
 */
public final class SpeechRequest {

    public enum Kind {
        /** 单字：优先预置单字音频。 */
        CHAR,
        /** 词组：优先预置词音频，没有就整词交给 TTS，不逐字拆。 */
        WORD,
        /** 整句 / 短文：优先预置整句音频，没有就整句交给 TTS。 */
        SENTENCE,
        /** 界面提示音（按钮反馈等），一般只走系统 TTS。 */
        UI
    }

    public final Kind kind;
    /** 要读的原文。 */
    public final String text;
    /** 单字 / 词组的带调拼音，可为 null；用于命中多音字变体音频。 */
    public final String pinyin;
    /** true 表示追加到当前朗读队列，false 表示打断当前朗读。 */
    public final boolean append;

    private SpeechRequest(Kind kind, String text, String pinyin, boolean append) {
        this.kind = kind;
        this.text = text == null ? "" : text;
        this.pinyin = pinyin;
        this.append = append;
    }

    public static SpeechRequest charOf(String text, String pinyin) {
        return new SpeechRequest(Kind.CHAR, text, pinyin, false);
    }

    public static SpeechRequest wordOf(String text, String pinyin) {
        return new SpeechRequest(Kind.WORD, text, pinyin, false);
    }

    public static SpeechRequest sentenceOf(String text) {
        return new SpeechRequest(Kind.SENTENCE, text, null, false);
    }

    public static SpeechRequest uiOf(String text) {
        return new SpeechRequest(Kind.UI, text, null, false);
    }

    /** 追加到当前朗读队列（逐段朗读时用）。 */
    public SpeechRequest appendToQueue() {
        return new SpeechRequest(kind, text, pinyin, true);
    }
}
