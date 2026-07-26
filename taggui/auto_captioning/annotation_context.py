import ast
import json
import re
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path


ANNOTATION_TYPES = ('auto', 'character', 'style', 'object', 'background')
UNKNOWN_CHARACTER_RE = re.compile(
    r'^(?:character\s*[:：]\s*)?unknown[\s_-]*character$', re.IGNORECASE)


@dataclass
class DatasetReviewResult:
    annotation_type: str
    confidence: float
    reason: str
    common_traits: str
    raw_response: str = ''
    vote_count: int = 0
    sample_count: int = 0


def build_dataset_review_prompt(sample_count: int) -> str:
    return (
        f'你正在审查一个图像训练数据集的 {sample_count} 张随机样本。'
        '请判断这个数据集最可能要训练的共同概念，只能选择以下一种：'
        'character（同一角色或高度一致的人物主体）、'
        'style（画风；当内容杂乱、主体不一致但视觉表达有共性时优先选择）、'
        'object（同一物品或同类物品）、'
        'background（没有稳定主体的风景、场景或背景）。'
        '只有在多数图片中能确认是同一角色时才选择 character；不要仅凭长发判断性别。'
        '只输出一个 JSON 对象，不要使用 Markdown，格式为：'
        '{"type":"character|style|object|background",'
        '"confidence":0.0,"reason":"简短中文理由",'
        '"common_traits":"可确认的共同特征；无法确认则留空"}'
    )


def parse_dataset_review_response(response: str) -> DatasetReviewResult:
    raw_response = response.strip()
    match = re.search(r'\{.*\}', raw_response, flags=re.DOTALL)
    data = {}
    if match:
        try:
            data = json.loads(match.group(0))
        except (json.JSONDecodeError, TypeError):
            try:
                parsed = ast.literal_eval(match.group(0))
                data = parsed if isinstance(parsed, dict) else {}
            except (SyntaxError, ValueError):
                data = {}

    def extract_field(*names: str) -> str:
        name_pattern = '|'.join(re.escape(name) for name in names)
        field_match = re.search(
            rf'(?:{name_pattern})\s*["\'：:]\s*["\']?([^\n}}]+)',
            raw_response, flags=re.IGNORECASE)
        return field_match.group(1).strip(' \'"，,。') if field_match else ''

    raw_type = str(data.get('type', '')).strip().lower()
    if not raw_type:
        raw_type = extract_field('type', '类型').lower()
    type_aliases = {
        '角色': 'character', '人物': 'character',
        '画风': 'style', '风格': 'style',
        '物品': 'object', '物体': 'object',
        '背景': 'background', '风景': 'background', '场景': 'background',
    }
    annotation_type = type_aliases.get(raw_type, raw_type)
    if annotation_type not in ANNOTATION_TYPES[1:]:
        lowered = raw_response.lower()
        annotation_type = next(
            (candidate for candidate in ANNOTATION_TYPES[1:]
             if candidate in lowered), 'style')

    confidence_value = data.get('confidence')
    if confidence_value in (None, ''):
        confidence_match = re.search(
            r'(?:confidence|置信度)\s*["\'：:]\s*([0-9.]+)',
            raw_response, flags=re.IGNORECASE)
        try:
            confidence = min(1.0, max(0.0, float(
                confidence_match.group(1)))) if confidence_match else 0.0
        except (TypeError, ValueError):
            confidence = 0.0
    else:
        try:
            confidence = min(1.0, max(0.0, float(confidence_value)))
        except (TypeError, ValueError):
            confidence = 0.0

    reason = str(data.get('reason', '')).strip()
    if not reason:
        reason = extract_field('reason', '理由')
    common_traits = data.get('common_traits', '')
    if not common_traits:
        common_traits = extract_field(
            'common_traits', 'common traits', '共同特征', '共同特点', '特征')
    if isinstance(common_traits, list):
        common_traits = '，'.join(str(item).strip() for item in common_traits
                                 if str(item).strip())
    else:
        common_traits = str(common_traits).strip()
    if not reason:
        reason = '模型未提供完整理由；当前建议根据样本多数判断。'
    return DatasetReviewResult(annotation_type, confidence, reason,
                               common_traits, raw_response, 1, 1)


def build_single_sample_review_prompt() -> str:
    return (
        '审查这张数据集样本，判断它最支持哪一种共同概念：'
        'character（同一角色或人物主体）、style（画风；主体不稳定时优先）、'
        'object（物品）、background（无稳定主体的风景或场景）。'
        '不要仅凭长发判断性别。只输出 JSON：'
        '{"type":"character|style|object|background",'
        '"confidence":0.0,"reason":"简短中文理由",'
        '"common_traits":"可确认的特征；无法确认则留空"}'
    )


def combine_dataset_review_results(
        results: list[DatasetReviewResult]) -> DatasetReviewResult:
    if not results:
        return DatasetReviewResult('style', 0.0, '没有得到有效审查结果。', '',
                                   vote_count=0, sample_count=0)
    counts = Counter(result.annotation_type for result in results)
    annotation_type, vote_count = counts.most_common(1)[0]
    # This is deliberately sample agreement, not a claim of absolute model
    # correctness. A 5/5 vote should therefore display as 100% consistency
    # even when individual responses omit a numeric confidence value.
    confidence = vote_count / len(results)
    traits = []
    for result in results:
        if result.common_traits and result.common_traits not in traits:
            traits.append(result.common_traits)
    reason_parts = []
    for result in results:
        if result.reason and result.reason not in reason_parts:
            reason_parts.append(result.reason)
    reason = (f'{vote_count}/{len(results)} 张样本支持“{annotation_type}”；'
              '已优先采用多数判断。' +
              (' ' + ' '.join(reason_parts[:2]) if reason_parts else ''))
    raw_response = '\n\n'.join(result.raw_response for result in results)
    return DatasetReviewResult(annotation_type, confidence, reason,
                               '；'.join(traits[:4]), raw_response,
                               vote_count, len(results))


def write_review_cache(dataset_directory: Path, sample_paths: list[Path],
                       prompt: str,
                       result: DatasetReviewResult | None = None) -> Path:
    cache_directory = dataset_directory / '.tagcache'
    cache_directory.mkdir(parents=True, exist_ok=True)
    cache_path = cache_directory / 'review.json'
    payload = {
        'sample_paths': [str(path) for path in sample_paths],
        'prompt': prompt,
        'result': asdict(result) if result else None,
    }
    cache_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2),
                          encoding='utf-8')
    return cache_path


def cleanup_review_cache(dataset_directory: Path | None) -> None:
    if not dataset_directory:
        return
    cache_directory = dataset_directory / '.tagcache'
    cache_path = cache_directory / 'review.json'
    try:
        cache_path.unlink(missing_ok=True)
        # Only remove the app-owned directory when it is empty. Any unrelated
        # user files are preserved.
        cache_directory.rmdir()
    except OSError:
        pass


def add_annotation_guidance(prompt: str, model_id: str,
                            context: dict) -> str:
    trigger_word = str(context.get('trigger_word', '')).strip()[:200]
    annotation_type = context.get('annotation_type', 'auto')
    attributes = str(context.get('attributes', '')).strip()[:1200]
    if not trigger_word:
        return prompt

    if model_id.startswith('Qwen/'):
        type_guidance = {
            'character': ('共同概念是同一角色。把用户确认的身份属性视为高优先级依据；'
                          '不要因为长发等单一外观特征臆测性别。'),
            'style': '共同概念是画风，不要把不同图片中的人物或物品误判成同一角色。',
            'object': '共同概念是物品，优先准确描述该物品及其状态。',
            'background': '共同概念是背景或场景，优先描述环境、空间和构图。',
            'auto': '将该触发词作为数据集共同概念的上下文，但不要猜测无法确认的信息。',
        }.get(annotation_type, '')
        guidance = (f'\n数据集指导：触发词为“{trigger_word}”。{type_guidance}'
                    '触发词会由程序写在结果首位，不要在描述正文中重复它。')
        if attributes:
            guidance += f' 用户确认的补充属性：{attributes}。'
        return prompt.rstrip() + guidance

    type_guidance = {
        'character': ('The shared concept is the same character. Treat confirmed '
                      'identity traits as authoritative. Never infer gender from '
                      'hair length alone. Do not output unknown_character or '
                      'character:unknown_character.'),
        'style': ('The shared concept is an art style. Do not treat varying '
                  'characters or objects as one identity.'),
        'object': ('The shared concept is an object. Prioritize the object and '
                   'its visible state.'),
        'background': ('The shared concept is a background or scene. Prioritize '
                       'environment, space, composition, and lighting.'),
        'auto': ('Use the trigger as context for the dataset shared concept, '
                 'without guessing uncertain facts.'),
    }.get(annotation_type, '')
    guidance = (f'\nDataset guidance: the trigger token is "{trigger_word}". '
                f'{type_guidance} The application will prefix the trigger token; '
                'do not repeat it in the generated tags.')
    if attributes:
        guidance += f' User-confirmed attributes: {attributes}.'
    return prompt.rstrip() + guidance


def apply_annotation_context(tags: list[str], context: dict | None) -> list[str]:
    if not context:
        return tags
    trigger_word = str(context.get('trigger_word', '')).strip()
    annotation_type = context.get('annotation_type', 'auto')
    cleaned_tags = []
    seen = set()
    for tag in tags:
        tag = tag.strip()
        if not tag:
            continue
        if trigger_word and tag.casefold() == trigger_word.casefold():
            continue
        if annotation_type == 'character' and UNKNOWN_CHARACTER_RE.match(tag):
            continue
        key = tag.casefold()
        if key in seen:
            continue
        seen.add(key)
        cleaned_tags.append(tag)
    if trigger_word:
        cleaned_tags.insert(0, trigger_word)
    return cleaned_tags
