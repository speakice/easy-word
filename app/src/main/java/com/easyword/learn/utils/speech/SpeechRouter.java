package com.easyword.learn.utils.speech;

import android.content.Context;

import com.easyword.learn.utils.TTSManager;

import java.util.ArrayList;
import java.util.List;

/**
 * 朗读路由：按“预置音频 → 系统 TTS”的顺序选音源，失败自动回退。
 *
 * <p>本 App 是纯离线应用，预置音频命中时音色和读音最稳定；没命中（例如用户
 * 自己添加的字、还没生成音频的字）就交给系统 TTS，不会读不出声。</p>
 *
 * <p>以后接入神经 TTS 时，只需要在 {@link #SpeechRouter(Context)} 里把它加到
 * {@code sources} 的末尾，不用改调用方。</p>
 */
public final class SpeechRouter {

    private static volatile SpeechRouter instance;

    private final List<SpeechSource> sources = new ArrayList<>();

    private SpeechRouter(Context context) {
        Context app = context.getApplicationContext();
        // 顺序就是回退顺序：预置音频优先，系统 TTS 兜底
        sources.add(new PrebakedAudioSource(app));
        sources.add(new SystemTtsSource(TTSManager.getInstance(app)));
    }

    public static SpeechRouter get(Context context) {
        if (instance == null) {
            synchronized (SpeechRouter.class) {
                if (instance == null) {
                    instance = new SpeechRouter(context.getApplicationContext());
                }
            }
        }
        return instance;
    }

    /**
     * 朗读。会先停掉上一段，避免两路声音叠在一起。
     *
     * @param callback 可为 null；回调都在主线程
     */
    public void speak(SpeechRequest request, SpeechCallback callback) {
        if (request == null || request.text.trim().isEmpty()) {
            return;
        }
        stop();
        speakFrom(0, request, callback == null ? SpeechCallback.NONE : callback);
    }

    private void speakFrom(int index, SpeechRequest request, SpeechCallback callback) {
        for (int i = index; i < sources.size(); i++) {
            final SpeechSource source = sources.get(i);
            if (!source.canHandle(request)) {
                continue;
            }
            final int next = i + 1;
            source.speak(request, new SpeechCallback() {
                @Override
                public void onStart(String ignored) {
                    callback.onStart(source.name());
                }

                @Override
                public void onRange(int start, int end) {
                    callback.onRange(start, end);
                }

                @Override
                public void onDone() {
                    callback.onDone();
                }

                @Override
                public void onError(String message) {
                    // 当前音源失败：静默换下一个，不打扰长辈
                    source.stop();
                    if (next < sources.size()) {
                        speakFrom(next, request, callback);
                    } else {
                        callback.onError(message);
                    }
                }
            });
            return;
        }
        callback.onError("no speech source");
    }

    /** 停止所有音源（翻页、退出页面时调用）。 */
    public void stop() {
        for (SpeechSource source : sources) {
            source.stop();
        }
    }
}
