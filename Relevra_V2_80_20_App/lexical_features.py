"""Fold-local pair TF-IDF. Pass lexical resume/JD texts only, never labels/IDs.
Use inside a sklearn Pipeline so fit is called only on the training fold.
"""
import numpy as np
from scipy.sparse import hstack
from sklearn.base import BaseEstimator, TransformerMixin
from sklearn.feature_extraction.text import TfidfVectorizer

class PairTfidf(TransformerMixin, BaseEstimator):
    def __init__(self,max_features=12000):
        self.max_features=max_features

    def fit(self,X,y=None):
        self.vectorizer_=TfidfVectorizer(max_features=self.max_features,ngram_range=(1,2),min_df=1,sublinear_tf=True,token_pattern=r'(?u)(?<!\w)[\w+#.]+')
        self.vectorizer_.fit(list(X['resume_lexical'])+list(X['jd_lexical']))
        return self

    def transform(self,X):
        r=self.vectorizer_.transform(X['resume_lexical'])
        j=self.vectorizer_.transform(X['jd_lexical'])
        # Shared vocabulary allows elementwise lexical overlap and absolute difference.
        return hstack([r,j,r.multiply(j),abs(r-j)],format='csr',dtype=np.float32)
