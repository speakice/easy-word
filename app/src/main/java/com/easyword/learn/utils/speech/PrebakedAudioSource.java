package com.easyword.learn.utils.speech;

import android.content.Context;
import android.content.res.AssetFileDescriptor;
import android.content.res.AssetManager;
import android.media.AudioAttributes;
import android.media.MediaPlayer;
import android.os.Handler;
import android.os.Looper;

import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;

/**
 * 预置音频音源：播放 {@code assets/audio/chars/*.m4a} 等文件。
 *
 * <p>开始播放前不会阻塞界面；文件缺失、解码失败或 700ms 内没起播都会回调
 * {@link SpeechCallback#onError(String)}，由 {@link SpeechRouter} 回退系统 TTS。</p>
 */
public final class PrebakedAudioSource implements SpeechSource {

    private static final long START_TIMEOUT_MS = 700L;

    private final Context appContext;
    private final AudioManifest manifest;
    private final Handler main = new Handler(Looper.getMainLooper());

    private MediaPlayer player;
    private SpeechCallback callback;
    private Runnable timeout;
    private boolean started;
    private boolean finished;

    public PrebakedAudioSource(Context context) {
        this.appContext = context.getApplicationContext();
        this.manifest = new AudioManifest(appContext);
    }

    @Override
    public String name() {
        return "audio";
    }

    @Override
    public boolean canHandle(SpeechRequest request) {
        return request != null
                && request.kind != SpeechRequest.Kind.UI
                && manifest.find(request.text, request.pinyin) != null;
    }

    @Override
    public void speak(SpeechRequest request, SpeechCallback cb) {
        stop();
        AudioManifest.Item item = manifest.find(request.text, request.pinyin);
        if (item == null) {
            cb.onError("audio missing");
            return;
        }
        callback = cb;
        started = false;
        finished = false;
        try {
            player = new MediaPlayer();
            player.setAudioAttributes(new AudioAttributes.Builder()
                    .setUsage(AudioAttributes.USAGE_MEDIA)
                    .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH)
                    .build());
            setDataSource(player, item);
            player.setOnPreparedListener(mp -> {
                if (finished) {
                    return;
                }
                started = true;
                cancelTimeout();
                mp.start();
                callback.onStart(name());
                callback.onRange(0, request.text.length());
            });
            player.setOnCompletionListener(mp -> {
                if (finished) {
                    return;
                }
                SpeechCallback done = callback;
                finish();
                if (done != null) {
                    done.onDone();
                }
            });
            player.setOnErrorListener((mp, what, extra) -> {
                if (finished) {
                    return true;
                }
                SpeechCallback error = callback;
                finish();
                if (error != null) {
                    error.onError("audio error " + what);
                }
                return true;
            });
            player.prepareAsync();
            timeout = () -> {
                if (!started && !finished) {
                    SpeechCallback error = callback;
                    finish();
                    if (error != null) {
                        error.onError("audio timeout");
                    }
                }
            };
            main.postDelayed(timeout, START_TIMEOUT_MS);
        } catch (Exception e) {
            SpeechCallback error = callback;
            finish();
            if (error != null) {
                error.onError("audio open failed: " + e.getMessage());
            }
        }
    }

    @Override
    public void stop() {
        finished = true;
        cancelTimeout();
        if (player != null) {
            try {
                player.stop();
            } catch (Exception ignore) {
                // 还没 prepare 完就 stop 会抛，忽略即可
            }
            try {
                player.release();
            } catch (Exception ignore) {
            }
            player = null;
        }
        callback = null;
    }

    private void finish() {
        finished = true;
        cancelTimeout();
        if (player != null) {
            try {
                player.reset();
            } catch (Exception ignore) {
            }
            try {
                player.release();
            } catch (Exception ignore) {
            }
            player = null;
        }
        callback = null;
    }

    private void cancelTimeout() {
        if (timeout != null) {
            main.removeCallbacks(timeout);
            timeout = null;
        }
    }

    private void setDataSource(MediaPlayer mp, AudioManifest.Item item) throws IOException {
        AssetManager assets = appContext.getAssets();
        String path = "audio/" + item.asset;
        try {
            AssetFileDescriptor fd = assets.openFd(path);
            try {
                mp.setDataSource(fd.getFileDescriptor(), fd.getStartOffset(), fd.getLength());
            } finally {
                fd.close();
            }
        } catch (IOException e) {
            // assets 被压缩时 openFd 会失败：复制到缓存再播，保证老机型也能用
            File cache = new File(appContext.getCacheDir(),
                    "speech_" + item.asset.replace('/', '_'));
            if (!cache.exists()) {
                try (InputStream in = assets.open(path);
                     FileOutputStream out = new FileOutputStream(cache)) {
                    byte[] buffer = new byte[8192];
                    int read;
                    while ((read = in.read(buffer)) != -1) {
                        out.write(buffer, 0, read);
                    }
                }
            }
            mp.setDataSource(cache.getAbsolutePath());
        }
    }
}
