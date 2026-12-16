import pandas as pd

df = pd.read_csv("structures.csv")

print(df.head())
print(df["type"].value_counts())