"""EfficientNet-B0 특징 추출층을 고정하고(서비스 또는 ImageNet 가중치) 확장 클래스 출력층을 CPU에서 다시 학습함.

2026-12-02 서비스 후보: --backbone imagenet, 61클래스. 실행 순서와 결과는 docs/ingredient-vision-improvement.md 6장.

1) extract: 이미지 → 1280차원 특징(증강 view 포함)을 .npz로 캐시
2) train: 캐시 특징으로 출력층 학습, 기존 51클래스 valid 보호 조건으로 에포크 선정, 체크포인트 저장
"""
import argparse
import csv
import hashlib
import json
import math
import random
import sys
import time
import zlib
from pathlib import Path

ML = Path(__file__).resolve().parent
sys.path.insert(0, str(ML))

NEW = ('apple', 'pear', 'banana', 'strawberry', 'mandarin')
# 서비스 ingredient_classifier.EXPANDED_CLASSES의 56번 이후와 같은 순서여야 함.
# 2026-12-02 검수에서 25장 이상 통과한 재료만(시금치·병아리콩·대구·바질·파슬리·오트밀·퀴노아는 사진 부족으로 제외).
DB_CLASSES = ('blueberry', 'walnut', 'lentil', 'lemon', 'bread')


def full_mapping(args):
    """56클래스 매핑 + 검수된 DB 재료 클래스(순서 유지, 앞에서부터 빠짐없이 있는 것만)."""
    mapping = dict(json.loads((args.dataset / 'class_indices.json').read_text(encoding='utf-8'))['efficientnet_imagefolder'])
    accepted_path = args.db / 'accepted.json'
    accepted = json.loads(accepted_path.read_text(encoding='utf-8')) if accepted_path.is_file() else {}
    for name in DB_CLASSES:
        if len(accepted.get(name, [])) < args.min_db_images:
            break
        mapping[name] = len(mapping)
    return mapping
SEED = 42


def sha256(path):
    with open(path, 'rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def load_backbone(args):
    """특징 추출용 모델. imagenet이면 미세조정 전 공개 사전학습 가중치(로컬 파일)를 씀."""
    if args.backbone == 'service':
        return load_base(args.checkpoint, args.checkpoint_sha256)[0]
    import timm
    from timm.models import load_checkpoint
    model = timm.create_model('efficientnet_b0.ra_in1k', pretrained=False)
    load_checkpoint(model, r'D:\MealFit_ingredient_models\pretrained\efficientnet_b0.ra_in1k.safetensors', strict=True)
    model.eval()
    return model


def load_base(checkpoint, expected):
    import torch
    import timm
    from evaluate import CompatiblePickle
    if sha256(checkpoint) != expected:
        raise ValueError('기준 체크포인트 SHA 불일치')
    state = torch.load(checkpoint, map_location='cpu', weights_only=False, pickle_module=CompatiblePickle)
    model = timm.create_model('efficientnet_b0.ra_in1k', pretrained=False, num_classes=51)
    model.load_state_dict(state['model'], strict=True)
    model.eval()
    return model, state


# 그룹(작성자·출처) 단위로 고정 분할해 같은 촬영자의 사진이 train·val에 섞이지 않게 함.
def group_split(group, val_ratio=0.2):
    return 'val' if zlib.crc32(group.encode('utf-8')) % 100 < val_ratio * 100 else 'train'


def commons_samples(folder, mapping):
    # 사람이 썸네일로 확인해 통과시킨 사진만 사용함(검색 결과에 토마토·그림·나무 등이 섞여 있음).
    samples = []
    if not (folder / 'metadata.csv').is_file() or not (folder / 'accepted.json').is_file():
        return samples
    accepted = {path for paths in json.loads((folder / 'accepted.json').read_text(encoding='utf-8')).values()
                for path in paths}
    for row in csv.DictReader((folder / 'metadata.csv').open(encoding='utf-8-sig')):
        if row['path'] not in accepted or row['class_name'] not in mapping:
            continue
        group = (row['artist'] or row['pageid']).lower()
        split = 'train' if group_split(group) == 'train' else 'new_val'
        samples.append((str(folder / row['path']), mapping[row['class_name']], split, 'commons'))
    return samples


def collect(args, mapping):
    """(path, target, split, source) 목록."""
    if args.part == 'db':
        return commons_samples(args.db, mapping)
    samples = []
    root = args.dataset / 'efficientnet'
    for split in ('train', 'valid'):
        for folder in sorted((root / split).iterdir()):
            if folder.is_dir():
                for path in sorted(folder.iterdir()):
                    if path.is_file():
                        samples.append((str(path), mapping[folder.name], 'train' if split == 'train' else 'old_valid',
                                        'stage4'))
    samples.extend(commons_samples(args.commons, mapping))
    if args.packeat:
        for folder in sorted((args.packeat / 'images').iterdir()):
            if folder.is_dir() and folder.name in mapping:
                for path in sorted(folder.iterdir()):
                    if path.suffix.lower() in ('.jpg', '.jpeg', '.png'):
                        samples.append((str(path), mapping[folder.name], 'diagnostic', 'packeat'))
    return samples


def extract(args):
    import numpy as np
    import torch
    import timm
    from train import classification_image_loader
    torch.manual_seed(SEED)
    random.seed(SEED)
    torch.set_num_threads(args.threads)
    model = load_backbone(args)
    config = timm.data.resolve_model_data_config(model)
    eval_tf = timm.data.create_transform(**config, is_training=False)
    train_tf = timm.data.create_transform(**config, is_training=True, scale=(0.35, 1.0), hflip=0.5,
                                          color_jitter=0.3)
    mapping = full_mapping(args)
    samples = collect(args, mapping)
    jobs = []  # (sample_index, view_kind)
    for index, (_, target, split, _) in enumerate(samples):
        jobs.append((index, 'eval'))
        if split == 'train':
            views = args.new_views if target >= 51 else args.old_views
            jobs.extend((index, 'aug') for _ in range(views))
    print('samples', len(samples), 'views', len(jobs), flush=True)
    feats = np.zeros((len(jobs), 1280), dtype=np.float16)
    started = time.time()
    cache = {}
    batch, positions = [], []

    def flush():
        with torch.inference_mode():
            x = torch.stack(batch)
            f = model.forward_head(model.forward_features(x), pre_logits=True)
        feats[positions] = f.numpy().astype(np.float16)
        batch.clear(); positions.clear()

    for position, (index, kind) in enumerate(jobs):
        path = samples[index][0]
        if path not in cache:
            cache.clear()
            cache[path] = classification_image_loader(path)
        image = cache[path]
        batch.append(eval_tf(image) if kind == 'eval' else train_tf(image))
        positions.append(position)
        if len(batch) == 32:
            flush()
        if position % 2000 == 0:
            print(position, round(time.time() - started), 's', flush=True)
    if batch:
        flush()
    cache = cache_path(args, args.part)
    np.savez(cache, feats=feats, sample=np.array([j[0] for j in jobs]), kind=np.array([j[1] for j in jobs]))
    with (cache.with_suffix('.samples.json')).open('w', encoding='utf-8') as stream:
        json.dump(samples, stream)
    print('done', round(time.time() - started), 's', flush=True)


def cache_path(args, part):
    suffix = '' if part == 'base' else '_' + part
    return args.cache.with_name(f'{args.cache.stem}_{args.backbone}{suffix}.npz')


def load_caches(args):
    import numpy as np
    feats, owner, kind, samples = [], [], [], []
    for part in ('base', 'db'):
        path = cache_path(args, part)
        if not path.is_file():
            if part == 'base':
                raise FileNotFoundError(path)
            continue
        data = np.load(path)
        rows = json.loads(path.with_suffix('.samples.json').read_text(encoding='utf-8'))
        feats.append(data['feats']); kind.append(data['kind']); owner.append(data['sample'] + len(samples))
        samples.extend(rows)
    return np.concatenate(feats), np.concatenate(owner), np.concatenate(kind), samples


def metrics_for(logits, targets, class_count):
    from train import classification_metrics
    top3 = logits.topk(3, dim=1).indices.tolist()
    return classification_metrics(targets.tolist(), [r[0] for r in top3], top3, class_count)


def train(args):
    import numpy as np
    import torch
    from evaluate import CompatiblePickle
    torch.manual_seed(SEED)
    raw, owner, kind, samples = load_caches(args)
    feats = torch.from_numpy(raw.astype(np.float32))
    mapping_full = full_mapping(args)
    C = len(mapping_full)
    print('classes', C, flush=True)
    targets = torch.tensor([samples[i][1] for i in owner])
    split = np.array([samples[i][2] for i in owner])
    is_eval = kind == 'eval'
    tr = torch.from_numpy(split == 'train')
    sets = {name: torch.from_numpy((split == name) & is_eval) for name in ('old_valid', 'new_val', 'diagnostic')}
    model = load_backbone(args)
    head = torch.nn.Linear(feats.shape[1], C)
    with torch.no_grad():
        head.weight.normal_(0, 0.01); head.bias.zero_()
        if args.backbone == 'service':
            head.weight[:51].copy_(model.classifier.weight); head.bias[:51].copy_(model.classifier.bias)
    if args.backbone == 'service':
        with torch.no_grad():
            base = metrics_for(model.classifier(feats[sets['old_valid']]), targets[sets['old_valid']], 51)
    else:
        # 서비스 51클래스 모델의 같은 valid 결과(2026-12-02 evaluate.py)를 기준으로 비교만 함.
        base = {'top1': 0.8164447017950203, 'macro_f1': 0.8029735478837441}
    print('baseline old_valid top1 %.4f macro_f1 %.4f' % (base['top1'], base['macro_f1']), flush=True)
    x, y = feats[tr], targets[tr]
    counts = torch.bincount(y, minlength=C).float()
    weights = (1 / counts.sqrt()); weights = weights / weights[y].mean()
    criterion = torch.nn.CrossEntropyLoss(weight=weights, label_smoothing=args.label_smoothing)
    optimizer = torch.optim.AdamW(head.parameters(), lr=args.lr, weight_decay=args.weight_decay)
    steps = args.epochs * math.ceil(len(y) / args.batch)
    scheduler = torch.optim.lr_scheduler.OneCycleLR(optimizer, max_lr=args.lr, total_steps=steps, pct_start=0.05)
    generator = torch.Generator().manual_seed(SEED)
    history, best = [], None
    for epoch in range(1, args.epochs + 1):
        order = torch.randperm(len(y), generator=generator)
        for start in range(0, len(y), args.batch):
            index = order[start:start + args.batch]
            loss = criterion(head(x[index]), y[index])
            optimizer.zero_grad(); loss.backward(); optimizer.step(); scheduler.step()
        with torch.no_grad():
            old = metrics_for(head(feats[sets['old_valid']]), targets[sets['old_valid']], C)
            new = metrics_for(head(feats[sets['new_val']]), targets[sets['new_val']], C) if sets['new_val'].any() else None
            diag = metrics_for(head(feats[sets['diagnostic']]), targets[sets['diagnostic']], C) if sets['diagnostic'].any() else None
        row = {'epoch': epoch, 'old_top1': old['top1'], 'old_macro_f1': old['old_macro_f1'],
               'new_val_top1': new['top1'] if new else None, 'new_val_macro_f1': new['new_macro_f1'] if new else None,
               'diag_top1': diag['top1'] if diag else None}
        guard = old['top1'] >= base['top1'] - args.max_old_drop and old['old_macro_f1'] >= base['macro_f1'] - args.max_old_drop
        score = (old['old_macro_f1'] + (new['new_macro_f1'] or 0)) / 2 if new else old['old_macro_f1']
        row.update(guard=guard, score=score)
        history.append(row)
        print(json.dumps({k: (round(v, 4) if isinstance(v, float) else v) for k, v in row.items()}), flush=True)
        if guard and (best is None or score > best[0]):
            best = (score, epoch, {k: v.clone() for k, v in head.state_dict().items()}, old, new, diag)
    if best is None:
        raise RuntimeError('기존 클래스 보호 조건을 통과한 에포크가 없음')
    score, epoch, head_state, old, new, diag = best
    full = model.state_dict()
    full['classifier.weight'] = head_state['weight']; full['classifier.bias'] = head_state['bias']
    mapping = {'efficientnet_imagefolder': mapping_full}
    args.output.mkdir(parents=True, exist_ok=True)
    out = args.output / f'efficientnet{C}_{args.backbone}_head.pt'
    torch.save({'model': full, 'class_indices': mapping, 'base_checkpoint_sha256': args.checkpoint_sha256,
                'method': 'frozen backbone + cached features, linear head retrain', 'epoch': epoch,
                'config': {k: str(v) for k, v in vars(args).items()}}, out)
    names = sorted(mapping['efficientnet_imagefolder'], key=mapping['efficientnet_imagefolder'].get)
    summary = {'selected_epoch': epoch, 'checkpoint': str(out), 'checkpoint_sha256': sha256(out),
               'baseline_old_valid': {'top1': base['top1'], 'macro_f1': base['macro_f1']},
               'old_valid': {k: old[k] for k in ('top1', 'top3', 'old_macro_f1')},
               'new_val': ({k: new[k] for k in ('top1', 'top3', 'new_macro_f1')} |
                           {'per_class_recall': {names[i]: new['per_class_recall'][i] for i in range(51, C)},
                            'samples': new['samples']}) if new else None,
               'packeat_diagnostic': ({k: diag[k] for k in ('top1', 'top3')} | {'samples': diag['samples'], 'per_class_recall': {names[i]: diag['per_class_recall'][i] for i in range(C) if diag['per_class_support'][i]}}) if diag else None,
               'history': history}
    (args.output / f'summary_{args.backbone}_{C}.json').write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding='utf-8')
    print(json.dumps({k: v for k, v in summary.items() if k != 'history'}, indent=1, ensure_ascii=False))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('step', choices=['extract', 'train'])
    parser.add_argument('--dataset', type=Path, default=Path(r'D:\MealFit_ingredient_data\foods_ingredients_v11_stage4_56_20261125'))
    parser.add_argument('--commons', type=Path, default=Path(r'D:\MealFit_ingredient_data\commons_fruit_train_20261202'))
    parser.add_argument('--db', type=Path, default=Path(r'D:\MealFit_ingredient_data\commons_db_train_20261202'))
    parser.add_argument('--part', choices=['base', 'db'], default='base')
    parser.add_argument('--min-db-images', type=int, default=25)
    parser.add_argument('--packeat', type=Path, default=Path(r'D:\MealFit_ingredient_data\evaluation_sources_v01_images\packeat_16901178'))
    parser.add_argument('--checkpoint', type=Path, default=Path(r'D:\MealFit_ingredient_runs\validation_audit_20261124\efficientnet\best.pt'))
    parser.add_argument('--checkpoint-sha256', default='e9273dfae7411a1ff654409d93ab70374c66aa6298904d4a3c9f22d7998ef1cb')
    parser.add_argument('--cache', type=Path, default=Path(r'D:\MealFit_ingredient_runs\head56_20261202\features.npz'))
    parser.add_argument('--output', type=Path, default=Path(r'D:\MealFit_ingredient_runs\head56_20261202'))
    parser.add_argument('--backbone', choices=['service', 'imagenet'], default='service')
    parser.add_argument('--threads', type=int, default=6)
    parser.add_argument('--old-views', type=int, default=1)
    parser.add_argument('--new-views', type=int, default=6)
    parser.add_argument('--epochs', type=int, default=40)
    parser.add_argument('--batch', type=int, default=256)
    parser.add_argument('--lr', type=float, default=1e-3)
    parser.add_argument('--weight-decay', type=float, default=1e-4)
    parser.add_argument('--label-smoothing', type=float, default=0.1)
    parser.add_argument('--max-old-drop', type=float, default=0.01)
    args = parser.parse_args()
    args.cache.parent.mkdir(parents=True, exist_ok=True)
    extract(args) if args.step == 'extract' else train(args)


if __name__ == '__main__':
    main()
