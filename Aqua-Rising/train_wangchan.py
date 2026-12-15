"""Fine-tune WangchanBERTa และประเมินด้วยชุด Test เดียวกับโมเดลพื้นฐาน (ควรใช้ GPU)"""
import torch
from sklearn.metrics import classification_report
from sklearn.model_selection import GroupShuffleSplit
from transformers import (AutoModelForSequenceClassification, AutoTokenizer,
                          Trainer, TrainingArguments)

from config import MODELS, TEST_IDS
from train_model import load_data

NAME = "airesearch/wangchanberta-base-att-spm-uncased"


class NewsSet(torch.utils.data.Dataset):
    def __init__(self, df, tok):
        self.enc = tok(list(df["text"]), truncation=True, padding="max_length", max_length=384)
        self.y = list(df["y"])

    def __len__(self):
        return len(self.y)

    def __getitem__(self, i):
        item = {k: torch.tensor(v[i]) for k, v in self.enc.items()}
        item["labels"] = torch.tensor(self.y[i])
        return item


def main():
    df = load_data()
    ids = set(TEST_IDS.read_text().split())
    test = df[df["news_id"].isin(ids)]
    rest = df[~df["news_id"].isin(ids) & ~df["event_id"].isin(test["event_id"])]
    gss = GroupShuffleSplit(n_splits=1, test_size=0.18, random_state=42)
    tr, va = next(gss.split(rest, rest["y"], rest["event_id"]))

    tok = AutoTokenizer.from_pretrained(NAME, use_fast=False)
    model = AutoModelForSequenceClassification.from_pretrained(NAME, num_labels=2)
    args = TrainingArguments(
        output_dir=str(MODELS / "wangchan_ckpt"), num_train_epochs=4,
        per_device_train_batch_size=16, learning_rate=2e-5, weight_decay=0.01,
        eval_strategy="epoch", save_strategy="epoch", load_best_model_at_end=True,
        save_total_limit=1, report_to="none")
    trainer = Trainer(model=model, args=args, train_dataset=NewsSet(rest.iloc[tr], tok),
                      eval_dataset=NewsSet(rest.iloc[va], tok))
    trainer.train()
    pred = trainer.predict(NewsSet(test, tok)).predictions.argmax(axis=1)
    print(classification_report(test["y"], pred, digits=3, zero_division=0))
    trainer.save_model(str(MODELS / "wangchan"))
    tok.save_pretrained(str(MODELS / "wangchan"))


if __name__ == "__main__":
    main()