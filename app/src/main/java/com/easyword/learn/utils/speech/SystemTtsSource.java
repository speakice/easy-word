package com.easyword.learn.utils.speech;

import android.os.Handler;
import android.os.Looper;
import android.speech.tts.TextToSpeech;
import android.speech.tts.UtteranceProgressListener;

import com.easyword.learn.utils.TTSManager;

/** 系统 TTS 音源：包装现有 {@link TTSManager}，把回调统一切到主线程。 */
public final class SystemTtsSource implements SpeechSource {

    private final TTSManager tts;
    private final Handler main = new Handler(Looper.getMainLooper());

    public SystemTtsSource(TTSManager tts) {
        this.tts = tts;
    }

    @Override
    public String name() {
        return "tts";
    }

    @Override
    public boolean canHandle(SpeechRequest request) {
        return request != null && !request.text.trim().isEmpty();
    }

    @Override
    public void speak(SpeechRequest request, SpeechCallback callback) {
        tts.speak(request.text,
                request.append ? TextToSpeech.QUEUE_ADD : TextToSpeech.QUEUE_FLUSH,
                new UtteranceProgressListener() {
                    @Override
                    public void onStart(String utteranceId) {
                        main.post(() -> callback.onStart(name()));
                    }

                    @Override
                    public void onRangeStart(String utteranceId, int start, int end, int frame) {
                        main.post(() -> callback.onRange(start, end));
                    }

                    @Override
                    public void onDone(String utteranceId) {
                        main.post(callback::onDone);
                    }

                    @Override
                    public void onError(String utteranceId) {
                        main.post(() -> callback.onError("tts error: " + utteranceId));
                    }
                });
    }

    @Override
    public void stop() {
        tts.stop();
    }
}
