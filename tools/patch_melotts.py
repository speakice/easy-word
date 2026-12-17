#!/usr/bin/env python3
"""给 MeloTTS 打一个“只加载中文”的小补丁，便于在构建机离线生成单字音频。

MeloTTS 上游的 melo/text/cleaner.py 会在 import 时把中、日、英、法、韩、西
六个语言模块全部加载，其中日语需要 MeCab，英语/法语/西语还会在 import 时
下载 BERT 词表。中文单字合成完全用不到这些依赖，所以这里改成按需 import。

用法:
    python3 tools/patch_melotts.py /path/to/MeloTTS

脚本是幂等的：检测到 easy-word 标记就跳过。
"""

import sys
from pathlib import Path

CLEANER_IMPORTS = """from . import chinese, japanese, english, chinese_mix, korean, french, spanish
from . import cleaned_text_to_sequence
import copy

language_module_map = {"ZH": chinese, "JP": japanese, "EN": english, 'ZH_MIX_EN': chinese_mix, 'KR': korean,
                    'FR': french, 'SP': spanish, 'ES': spanish}"""

CLEANER_LAZY = """from . import cleaned_text_to_sequence
import copy

# easy-word lazy patch: 只加载当前语言，中文推理不再被日/英/法/西依赖拖住
_LOADED_LANGUAGE_MODULES = {}


def _language_module(language):
    module = _LOADED_LANGUAGE_MODULES.get(language)
    if module is not None:
        return module
    if language == "ZH":
        from . import chinese as module
    elif language == "JP":
        from . import japanese as module
    elif language == "EN":
        from . import english as module
    elif language == "ZH_MIX_EN":
        from . import chinese_mix as module
    elif language == "KR":
        from . import korean as module
    elif language == "FR":
        from . import french as module
    elif language in ("SP", "ES"):
        from . import spanish as module
    else:
        raise ValueError("unsupported language: " + language)
    _LOADED_LANGUAGE_MODULES[language] = module
    return module"""

BERT_OLD = """def get_bert(norm_text, word2ph, language, device):
    from .chinese_bert import get_bert_feature as zh_bert
    from .english_bert import get_bert_feature as en_bert
    from .japanese_bert import get_bert_feature as jp_bert
    from .chinese_mix import get_bert_feature as zh_mix_en_bert
    from .spanish_bert import get_bert_feature as sp_bert
    from .french_bert import get_bert_feature as fr_bert
    from .korean import get_bert_feature as kr_bert

    lang_bert_func_map = {"ZH": zh_bert, "EN": en_bert, "JP": jp_bert, 'ZH_MIX_EN': zh_mix_en_bert, 
                          'FR': fr_bert, 'SP': sp_bert, 'ES': sp_bert, "KR": kr_bert}
    bert = lang_bert_func_map[language](norm_text, word2ph, device)
    return bert"""

BERT_LAZY = """def get_bert(norm_text, word2ph, language, device):
    # easy-word lazy patch: 只加载当前语言的 BERT 模块
    if language == "ZH":
        from .chinese_bert import get_bert_feature
    elif language == "EN":
        from .english_bert import get_bert_feature
    elif language == "JP":
        from .japanese_bert import get_bert_feature
    elif language == "ZH_MIX_EN":
        from .chinese_mix import get_bert_feature
    elif language in ("SP", "ES"):
        from .spanish_bert import get_bert_feature
    elif language == "FR":
        from .french_bert import get_bert_feature
    elif language == "KR":
        from .korean import get_bert_feature
    else:
        raise ValueError("unsupported language: " + language)
    return get_bert_feature(norm_text, word2ph, device)"""


def patch_cleaner(path):
    text = path.read_text(encoding="utf-8")
    if "easy-word lazy patch" in text:
        print("已打过补丁，跳过", path)
        return
    if CLEANER_IMPORTS not in text:
        raise SystemExit(f"{path} 的 import 段与预期不一致，请先确认 MeloTTS 版本")
    text = text.replace(CLEANER_IMPORTS, CLEANER_LAZY)
    text = text.replace("language_module_map[language]", "_language_module(language)")
    path.write_text(text, encoding="utf-8")
    print("已修改", path)


def patch_bert(path):
    text = path.read_text(encoding="utf-8")
    if "easy-word lazy patch" in text:
        print("已打过补丁，跳过", path)
        return
    if BERT_OLD not in text:
        raise SystemExit(f"{path} 的 get_bert 与预期不一致，请先确认 MeloTTS 版本")
    path.write_text(text.replace(BERT_OLD, BERT_LAZY), encoding="utf-8")
    print("已修改", path)


def patch_chinese(path):
    text = path.read_text(encoding="utf-8")
    old = "    from text import chinese_bert"
    new = "    from . import chinese_bert  # easy-word lazy patch"
    if old in text:
        path.write_text(text.replace(old, new), encoding="utf-8")
        print("已修改", path)


def main():
    if len(sys.argv) != 2:
        raise SystemExit("用法: python3 tools/patch_melotts.py /path/to/MeloTTS")
    root = Path(sys.argv[1])
    if not (root / "melo/text/cleaner.py").is_file():
        raise SystemExit(f"{root} 不像 MeloTTS 仓库")
    patch_cleaner(root / "melo/text/cleaner.py")
    patch_bert(root / "melo/text/__init__.py")
    patch_chinese(root / "melo/text/chinese.py")


if __name__ == "__main__":
    main()
