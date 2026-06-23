// src/components/AssignIdentityDialog.js
import React, { useState, useEffect } from 'react';
import {
  Dialog, DialogTitle, DialogContent, DialogActions, Button, TextField,
  Box, Avatar, Typography, CircularProgress, Alert
} from '@mui/material';
import PersonIcon from '@mui/icons-material/Person';

function AssignIdentityDialog({ open, unknownPersonData, onAssign, onClose }) {
  const [newStudentId, setNewStudentId] = useState('');
  const [newName, setNewName] = useState('');
  const [isProcessing, setIsProcessing] = useState(false);
  const [error, setError] = useState('');

  // 当对话框打开或数据变化时，重置表单
  useEffect(() => {
    if (open) {
      setNewStudentId('');
      setNewName('');
      setError('');
      setIsProcessing(false);
    }
  }, [open]);

  const handleAssign = async () => {
    if (!newStudentId || !newName) {
      setError('新学号和新姓名不能为空。');
      return;
    }

    setIsProcessing(true);
    setError('');

    try {
      // 直接调用 App.js 传来的 onAssign 函数
      // onAssign 预期接收 (unknownId, newStudentId, newName)
      await onAssign(unknownPersonData.student_id, newStudentId, newName);
      // 成功后，关闭对话框的操作由 App.js 在 onAssign 回调完成后触发 (通过调用 handleCloseAssignDialog)
      // onClose(); // 不在这里直接调用 onClose
    } catch (err) {
      // App.js 中的 onAssign 应该处理错误并在 App 级别设置状态
      // 这里只显示通用提示或由 App.js 设置的错误
      console.error('分配身份过程中出错 (可能在调用API时):', err);
      setError(`分配身份失败: ${err.message || '请检查输入或稍后重试。'}`);
    } finally {
      // 不论成功失败，这里都应该结束处理状态，除非 App.js 的状态管理更复杂
      // 如果 onAssign 是异步的且 App.js 会处理加载状态，这里可以不用设置
      // 但为了简单，我们在这里设置回 false
       setIsProcessing(false);
    }
  };

  const handleClose = () => {
    if (!isProcessing) {
      onClose(); // 调用父组件传来的关闭函数
    }
  };

  return (
    <Dialog open={open} onClose={handleClose} maxWidth="xs" fullWidth>
      <DialogTitle>为未知人员分配身份</DialogTitle>
      <DialogContent>
        {error && <Alert severity="error" sx={{ mb: 2 }}>{error}</Alert>}
        <Box sx={{ display: 'flex', alignItems: 'center', mb: 2, gap: 2 }}>
          <Avatar
            src={unknownPersonData?.avatarUrl || undefined}
            sx={{ width: 56, height: 56 }}
          >
            {!unknownPersonData?.avatarUrl && <PersonIcon />}
          </Avatar>
          <Typography variant="body1">
            当前临时 ID: <strong>{unknownPersonData?.student_id || 'N/A'}</strong>
          </Typography>
        </Box>
        <TextField
          autoFocus
          margin="dense"
          id="assign-new-studentId"
          label="新学号"
          type="text"
          fullWidth
          variant="outlined"
          value={newStudentId}
          onChange={(e) => setNewStudentId(e.target.value)}
          disabled={isProcessing}
          sx={{ mb: 2 }}
        />
        <TextField
          margin="dense"
          id="assign-new-name"
          label="新姓名"
          type="text"
          fullWidth
          variant="outlined"
          value={newName}
          onChange={(e) => setNewName(e.target.value)}
          disabled={isProcessing}
          sx={{ mb: 2 }}
        />
      </DialogContent>
      <DialogActions sx={{ p: '16px 24px' }}>
        <Button onClick={handleClose} disabled={isProcessing} color="secondary">
          取消
        </Button>
        <Button onClick={handleAssign} disabled={isProcessing || !newStudentId || !newName} variant="contained">
          {isProcessing ? <CircularProgress size={24} color="inherit" /> : '确认分配'}
        </Button>
      </DialogActions>
    </Dialog>
  );
}

export default AssignIdentityDialog;