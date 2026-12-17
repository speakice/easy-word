package com.easyword.learn.utils.speech;

/**
 * 朗读回调。所有回调都会被 {@link SpeechRouter} 切到主线程，方便直接更新界面。
 */
public interface SpeechCallback {

    /** 开始播放；source 为 "audio" 或 "tts"。 */
    void onStart(String source);

    /** 朗读位置（原文下标），用于逐字高亮；引擎不支持时不会回调。 */
    void onRange(int start, int end);

    void onDone();

    /** 当前音源失败，路由会尝试下一个音源；全部失败才回调这里。 */
    void onError(String message);

    /** 不需要回调时用的空实现。 */
    SpeechCallback NONE = new SpeechCallback() {
        @Override
        public void onStart(String source) {
        }

        @Override
        public void onRange(int start, int end) {
        }

        @Override
        public void onDone() {
        }

        @Override
        public void onError(String message) {
        }
    };
}
