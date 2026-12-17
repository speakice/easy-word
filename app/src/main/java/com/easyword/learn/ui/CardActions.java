package com.easyword.learn.ui;

import android.content.Context;

import com.easyword.learn.adapter.WordPagerAdapter;
import com.easyword.learn.data.Word;
import com.easyword.learn.utils.VibrateUtil;
import com.easyword.learn.utils.speech.SpeechCallback;
import com.easyword.learn.utils.speech.SpeechRequest;
import com.easyword.learn.utils.speech.SpeechRouter;
import com.easyword.learn.viewmodel.WordViewModel;

/**
 * 卡片交互的通用实现：单击朗读、双击/左滑收藏、右滑擦除、播放按钮朗读。
 * 首页与“字表学习页”共用。
 */
public class CardActions implements WordPagerAdapter.CardListener {

    private final WordViewModel viewModel;
    private final Context context;

    public CardActions(WordViewModel viewModel, Context context) {
        this.viewModel = viewModel;
        this.context = context;
    }

    @Override
    public void onWordTap(Word word) {
        // 单字优先播预置音频；没有就自动回退系统 TTS
        SpeechRouter.get(context).speak(
                SpeechRequest.charOf(word.getWord(), word.getPinyin()),
                SpeechCallback.NONE);
    }

    @Override
    public void onWordDoubleTap(Word word) {
        viewModel.toggleFavorite(word);
        VibrateUtil.vibrate(context, 30);
    }

    @Override
    public void onClearStroke(Word word) {
        VibrateUtil.vibrate(context, 20);
    }

    @Override
    public void onSaveDrawing(android.view.View drawingView, Word word) {
        if (context instanceof android.app.Activity) {
            com.easyword.learn.utils.WritingExporter.save(
                    (android.app.Activity) context, drawingView, word.getWord());
        }
    }

    @Override
    public void onSpeak(String text) {
        if (text == null || text.trim().isEmpty()) {
            return;
        }
        // 词组 / 整句没有预置音频时，整段交给系统 TTS，不逐字拆读
        SpeechRouter.get(context).speak(
                SpeechRequest.sentenceOf(text), SpeechCallback.NONE);
    }
}
