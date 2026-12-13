"""Fold-local hybrid feature transformer; no IDs, labels, groups or review metadata."""
from sklearn.base import BaseEstimator,TransformerMixin
from sklearn.preprocessing import StandardScaler
from scipy.sparse import csr_matrix,hstack
from lexical_features import PairTfidf

DENSE_COLUMNS=('sbert_best_chunk_similarity','sbert_mean_chunk_similarity','jd_skill_count','jd_no_recognized_skills','resume_skill_count','mentioned_count','affirmative_count','negative_count','aspirational_count','mention_only_count','unmentioned_count','mention_coverage','affirmative_coverage','negative_coverage','aspirational_coverage','conflicting_evidence_count','conflicting_evidence_coverage','limited_count','limited_coverage')

class HybridFeatures(TransformerMixin,BaseEstimator):
    def __init__(self,dense_columns=DENSE_COLUMNS,max_features=12000):
        self.dense_columns=dense_columns;self.max_features=max_features
    def fit(self,X,y=None):
        self.lexical_=PairTfidf(max_features=self.max_features).fit(X)
        self.scaler_=StandardScaler().fit(X[list(self.dense_columns)])
        return self
    def transform(self,X):
        return hstack([self.lexical_.transform(X),csr_matrix(self.scaler_.transform(X[list(self.dense_columns)]))],format='csr')
