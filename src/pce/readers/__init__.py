"""Readers turn each distorted source file into clean rows.

Every row keeps a Source (file, sheet, row) so it can be traced back, and
anything odd becomes an Issue in the data quality report instead of being hidden.
"""
