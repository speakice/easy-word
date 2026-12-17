package com.easyword.learn.utils.speech;

/** 一个朗读音源：预置音频、系统 TTS，以后可以再加神经 TTS。 */
public interface SpeechSource {

    /** 音源名称，用于回调里区分（"audio" / "tts"）。 */
    String name();

    /** 这个请求能不能由当前音源处理。 */
    boolean canHandle(SpeechRequest request);

    /** 开始朗读；失败时回调 onError，由路由决定是否回退。 */
    void speak(SpeechRequest request, SpeechCallback callback);

    /** 停止当前播放（不影响其它音源）。 */
    void stop();
}
