from export_live_migration import select_column


def test_clob_projection_preserves_json_as_complete_text():
    assert select_column({'name':'SNAPSHOT_JSON','type':'CLOB'}) == 'TO_CLOB("SNAPSHOT_JSON")'
    assert select_column({'name':'notes"text','type':'CLOB'}) == 'TO_CLOB("notes""text")'


def test_non_clob_columns_keep_original_types():
    for data_type in ['NUMBER','DATE','VARCHAR2','BLOB']:
        assert select_column({'name':'VALUE','type':data_type}) == '"VALUE"'
