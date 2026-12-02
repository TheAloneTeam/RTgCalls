import 'dart:ffi';
import 'package:ffi/ffi.dart';

typedef _VersionC = Pointer<Utf8> Function();
typedef _VersionDart = Pointer<Utf8> Function();
typedef _AbiC = Uint32 Function();
typedef _AbiDart = int Function();
typedef _RbCreateC = Pointer<Void> Function(Size);
typedef _RbCreateDart = Pointer<Void> Function(int);
typedef _RbDestroyC = Void Function(Pointer<Void>);
typedef _RbDestroyDart = void Function(Pointer<Void>);
typedef _RbSizeC = Size Function(Pointer<Void>);
typedef _RbSizeDart = int Function(Pointer<Void>);

void main() {
  final lib = DynamicLibrary.open('../../native/build/librtgcore.so');
  final version = lib.lookupFunction<_VersionC, _VersionDart>('rtgcore_version');
  final abi = lib.lookupFunction<_AbiC, _AbiDart>('rtgcore_abi_version');
  final rbCreate = lib.lookupFunction<_RbCreateC, _RbCreateDart>('rtgcore_ring_buffer_create');
  final rbDestroy = lib.lookupFunction<_RbDestroyC, _RbDestroyDart>('rtgcore_ring_buffer_destroy');
  final rbSize = lib.lookupFunction<_RbSizeC, _RbSizeDart>('rtgcore_ring_buffer_size');

  if (version().toDartString() != '0.1.0' || abi() != 1) {
    throw StateError('Unexpected RTgCore version/ABI');
  }
  final rb = rbCreate(64);
  if (rb == nullptr || rbSize(rb) != 0) {
    throw StateError('RingBuffer allocation failed');
  }
  rbDestroy(rb);
  print('All Dart FFI RTgCore tests passed.');
}
