import unittest
from reproduce import load_models
from rf_core import SPECS,params,fold_map,stable_forest_bytes
from pathlib import Path
class ForestTests(unittest.TestCase):
    def test_artifacts(self):
        models=load_models()
        self.assertEqual(set(models),set(SPECS))
        for t,m in models.items():
            self.assertEqual(m.get_params(),params(t))
            self.assertEqual(m.n_features_in_,SPECS[t][2])
            self.assertTrue(set(m.feature_names_in_).isdisjoint(SPECS))
            self.assertEqual(len(m.estimators_),SPECS[t][5])
            b=(Path(__file__).parent/'models'/(t+'.pkl')).read_bytes()
            self.assertEqual(b,stable_forest_bytes(b))
    def test_folds(self):
        codes=['AAA','BBB','CCC','DDD','EEE','FFF']
        self.assertEqual(fold_map(codes),fold_map(list(reversed(codes))))
if __name__=='__main__':unittest.main()
