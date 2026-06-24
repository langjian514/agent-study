-- 迁移脚本：修复 DocumentChunk 表字段名
-- 如果 column 不存在则添加
SET @dbname = 'rag_system';
SET @tablename = 'document_chunks';
SET @columnname = 'chunk_metadata';

SET @preparedStatement = (SELECT IF(
  (SELECT COUNT(*) FROM INFORMATION_SCHEMA.COLUMNS
   WHERE TABLE_SCHEMA = @dbname
   AND TABLE_NAME = @tablename
   AND COLUMN_NAME = @columnname) > 0,
  'SELECT 1',
  CONCAT('ALTER TABLE ', @tablename, ' ADD COLUMN ', @columnname, ' JSON COMMENT "分块元数据(页码、位置等)";')
));

PREPARE stmt FROM @preparedStatement;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;
