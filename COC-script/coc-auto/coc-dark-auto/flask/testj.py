dict1 = { 
    "test": {"positions": [1,2,3]},
    "test2": {"positions": [4,5,6]}
    }


new_data = {"test2": {"positions": [7,8,9]}}

dict1.update(new_data)
print(dict1)