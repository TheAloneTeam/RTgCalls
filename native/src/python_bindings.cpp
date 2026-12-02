#define PY_SSIZE_T_CLEAN
#include <Python.h>

#include <cstring>
#include <memory>
#include <stdexcept>
#include <vector>

#include "rtgcore/audio_processor.hpp"
#include "rtgcore/ring_buffer.hpp"
#include "rtgcore/version.h"
#include "rtgcore/video_buffer.hpp"

namespace {

struct RingBufferObject {
    PyObject_HEAD
    rtgcore::RingBuffer* impl;
};

void RingBuffer_dealloc(RingBufferObject* self) {
    delete self->impl;
    self->impl = nullptr;
    Py_TYPE(self)->tp_free(reinterpret_cast<PyObject*>(self));
}

int RingBuffer_init(RingBufferObject* self, PyObject* args, PyObject* kwds) {
    static const char* kwlist[] = {"capacity", nullptr};
    Py_ssize_t capacity = 0;
    if (!PyArg_ParseTupleAndKeywords(args, kwds, "n", const_cast<char**>(kwlist), &capacity)) {
        return -1;
    }
    if (capacity <= 0) {
        PyErr_SetString(PyExc_ValueError, "capacity must be > 0");
        return -1;
    }
    try {
        delete self->impl;
        self->impl = new rtgcore::RingBuffer(static_cast<std::size_t>(capacity));
    } catch (const std::exception& exc) {
        PyErr_SetString(PyExc_RuntimeError, exc.what());
        return -1;
    }
    return 0;
}

PyObject* RingBuffer_write(RingBufferObject* self, PyObject* arg) {
    Py_buffer view;
    if (PyObject_GetBuffer(arg, &view, PyBUF_SIMPLE) != 0) {
        return nullptr;
    }
    std::size_t written = 0;
    Py_BEGIN_ALLOW_THREADS
    written = self->impl->write(
        static_cast<const std::uint8_t*>(view.buf),
        static_cast<std::size_t>(view.len));
    Py_END_ALLOW_THREADS
    PyBuffer_Release(&view);
    return PyLong_FromSize_t(written);
}

PyObject* RingBuffer_read(RingBufferObject* self, PyObject* arg) {
    Py_ssize_t n = PyLong_AsSsize_t(arg);
    if (n < 0) {
        if (!PyErr_Occurred()) {
            PyErr_SetString(PyExc_ValueError, "read size must be >= 0");
        }
        return nullptr;
    }
    if (n == 0) {
        return PyBytes_FromStringAndSize("", 0);
    }
    PyObject* out = PyBytes_FromStringAndSize(nullptr, n);
    if (out == nullptr) {
        return nullptr;
    }
    auto* dest = reinterpret_cast<std::uint8_t*>(PyBytes_AS_STRING(out));
    std::size_t read_bytes = 0;
    Py_BEGIN_ALLOW_THREADS
    read_bytes = self->impl->read(dest, static_cast<std::size_t>(n));
    Py_END_ALLOW_THREADS
    if (read_bytes < static_cast<std::size_t>(n)) {
        if (_PyBytes_Resize(&out, static_cast<Py_ssize_t>(read_bytes)) < 0) {
            return nullptr;
        }
    }
    return out;
}

PyObject* RingBuffer_size(RingBufferObject* self, PyObject* Py_UNUSED(ignored)) {
    return PyLong_FromSize_t(self->impl->size());
}

PyObject* RingBuffer_capacity(RingBufferObject* self, PyObject* Py_UNUSED(ignored)) {
    return PyLong_FromSize_t(self->impl->capacity());
}

PyObject* RingBuffer_free_space(RingBufferObject* self, PyObject* Py_UNUSED(ignored)) {
    return PyLong_FromSize_t(self->impl->free_space());
}

PyObject* RingBuffer_clear(RingBufferObject* self, PyObject* Py_UNUSED(ignored)) {
    self->impl->clear();
    Py_RETURN_NONE;
}

PyMethodDef RingBuffer_methods[] = {
    {"write", reinterpret_cast<PyCFunction>(RingBuffer_write), METH_O, "Write bytes into ring buffer."},
    {"read", reinterpret_cast<PyCFunction>(RingBuffer_read), METH_O, "Read up to n bytes from ring buffer."},
    {"size", reinterpret_cast<PyCFunction>(RingBuffer_size), METH_NOARGS, "Current buffered byte count."},
    {"capacity", reinterpret_cast<PyCFunction>(RingBuffer_capacity), METH_NOARGS, "Buffer capacity in bytes."},
    {"free_space", reinterpret_cast<PyCFunction>(RingBuffer_free_space), METH_NOARGS, "Remaining free bytes."},
    {"clear", reinterpret_cast<PyCFunction>(RingBuffer_clear), METH_NOARGS, "Clear all buffered bytes."},
    {nullptr, nullptr, 0, nullptr},
};

PyTypeObject RingBufferType = {
    PyVarObject_HEAD_INIT(nullptr, 0)
    "rtgcalls._rtgcore.RingBuffer",
    sizeof(RingBufferObject),
    0,
    reinterpret_cast<destructor>(RingBuffer_dealloc),
    0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
    Py_TPFLAGS_DEFAULT,
    "Thread-safe bounded byte ring buffer.",
    0, 0, 0, 0, 0, 0,
    RingBuffer_methods,
    0, 0, 0, 0, 0, 0, 0,
    reinterpret_cast<initproc>(RingBuffer_init),
    0,
    PyType_GenericNew,
};

struct VideoFrameBufferObject {
    PyObject_HEAD
    rtgcore::VideoFrameBuffer* impl;
};

void VideoFrameBuffer_dealloc(VideoFrameBufferObject* self) {
    delete self->impl;
    self->impl = nullptr;
    Py_TYPE(self)->tp_free(reinterpret_cast<PyObject*>(self));
}

int VideoFrameBuffer_init(VideoFrameBufferObject* self, PyObject* args, PyObject* kwds) {
    static const char* kwlist[] = {"max_frames", nullptr};
    Py_ssize_t max_frames = 0;
    if (!PyArg_ParseTupleAndKeywords(args, kwds, "n", const_cast<char**>(kwlist), &max_frames)) {
        return -1;
    }
    if (max_frames <= 0) {
        PyErr_SetString(PyExc_ValueError, "max_frames must be > 0");
        return -1;
    }
    try {
        delete self->impl;
        self->impl = new rtgcore::VideoFrameBuffer(static_cast<std::size_t>(max_frames));
    } catch (const std::exception& exc) {
        PyErr_SetString(PyExc_RuntimeError, exc.what());
        return -1;
    }
    return 0;
}

PyObject* VideoFrameBuffer_push(VideoFrameBufferObject* self, PyObject* arg) {
    Py_buffer view;
    if (PyObject_GetBuffer(arg, &view, PyBUF_SIMPLE) != 0) {
        return nullptr;
    }
    std::vector<std::uint8_t> frame(
        static_cast<const std::uint8_t*>(view.buf),
        static_cast<const std::uint8_t*>(view.buf) + view.len);
    PyBuffer_Release(&view);

    bool ok = false;
    Py_BEGIN_ALLOW_THREADS
    ok = self->impl->push(std::move(frame));
    Py_END_ALLOW_THREADS
    return PyBool_FromLong(ok ? 1 : 0);
}

PyObject* VideoFrameBuffer_pop(VideoFrameBufferObject* self, PyObject* Py_UNUSED(ignored)) {
    std::optional<std::vector<std::uint8_t>> frame;
    Py_BEGIN_ALLOW_THREADS
    frame = self->impl->pop();
    Py_END_ALLOW_THREADS
    if (!frame.has_value()) {
        Py_RETURN_NONE;
    }
    return PyBytes_FromStringAndSize(
        reinterpret_cast<const char*>(frame->data()),
        static_cast<Py_ssize_t>(frame->size()));
}

PyObject* VideoFrameBuffer_size(VideoFrameBufferObject* self, PyObject* Py_UNUSED(ignored)) {
    return PyLong_FromSize_t(self->impl->size());
}

PyObject* VideoFrameBuffer_capacity(VideoFrameBufferObject* self, PyObject* Py_UNUSED(ignored)) {
    return PyLong_FromSize_t(self->impl->capacity());
}

PyObject* VideoFrameBuffer_dropped_frames(VideoFrameBufferObject* self, PyObject* Py_UNUSED(ignored)) {
    return PyLong_FromSize_t(self->impl->dropped_frames());
}

PyObject* VideoFrameBuffer_clear(VideoFrameBufferObject* self, PyObject* Py_UNUSED(ignored)) {
    self->impl->clear();
    Py_RETURN_NONE;
}

PyMethodDef VideoFrameBuffer_methods[] = {
    {"push", reinterpret_cast<PyCFunction>(VideoFrameBuffer_push), METH_O, "Push a video frame."},
    {"pop", reinterpret_cast<PyCFunction>(VideoFrameBuffer_pop), METH_NOARGS, "Pop oldest video frame or None."},
    {"size", reinterpret_cast<PyCFunction>(VideoFrameBuffer_size), METH_NOARGS, "Current queued frame count."},
    {"capacity", reinterpret_cast<PyCFunction>(VideoFrameBuffer_capacity), METH_NOARGS, "Maximum frame capacity."},
    {"dropped_frames", reinterpret_cast<PyCFunction>(VideoFrameBuffer_dropped_frames), METH_NOARGS, "Count of dropped frames."},
    {"clear", reinterpret_cast<PyCFunction>(VideoFrameBuffer_clear), METH_NOARGS, "Clear all queued frames."},
    {nullptr, nullptr, 0, nullptr},
};

PyTypeObject VideoFrameBufferType = {
    PyVarObject_HEAD_INIT(nullptr, 0)
    "rtgcalls._rtgcore.VideoFrameBuffer",
    sizeof(VideoFrameBufferObject),
    0,
    reinterpret_cast<destructor>(VideoFrameBuffer_dealloc),
    0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
    Py_TPFLAGS_DEFAULT,
    "Thread-safe bounded video frame buffer.",
    0, 0, 0, 0, 0, 0,
    VideoFrameBuffer_methods,
    0, 0, 0, 0, 0, 0, 0,
    reinterpret_cast<initproc>(VideoFrameBuffer_init),
    0,
    PyType_GenericNew,
};

PyObject* py_version(PyObject* Py_UNUSED(self), PyObject* Py_UNUSED(ignored)) {
    return PyUnicode_FromString(RTGCORE_VERSION);
}

PyObject* py_scale_pcm16_volume(PyObject* Py_UNUSED(self), PyObject* args) {
    Py_buffer view;
    int volume = 100;
    if (!PyArg_ParseTuple(args, "y*i", &view, &volume)) {
        return nullptr;
    }
    if (view.len % 2 != 0) {
        PyBuffer_Release(&view);
        PyErr_SetString(PyExc_ValueError, "PCM16 buffer byte length must be even");
        return nullptr;
    }
    PyObject* out = PyBytes_FromStringAndSize(nullptr, view.len);
    if (out == nullptr) {
        PyBuffer_Release(&view);
        return nullptr;
    }
    const auto sample_count = static_cast<std::size_t>(view.len / 2);
    const auto* in_ptr = static_cast<const std::int16_t*>(view.buf);
    auto* out_ptr = reinterpret_cast<std::int16_t*>(PyBytes_AS_STRING(out));

    Py_BEGIN_ALLOW_THREADS
    rtgcore::scale_pcm16_volume(in_ptr, out_ptr, sample_count, volume);
    Py_END_ALLOW_THREADS

    PyBuffer_Release(&view);
    return out;
}

PyObject* py_mix_pcm16(PyObject* Py_UNUSED(self), PyObject* args) {
    Py_buffer view_a;
    Py_buffer view_b;
    if (!PyArg_ParseTuple(args, "y*y*", &view_a, &view_b)) {
        return nullptr;
    }
    if (view_a.len != view_b.len || view_a.len % 2 != 0) {
        PyBuffer_Release(&view_a);
        PyBuffer_Release(&view_b);
        PyErr_SetString(PyExc_ValueError, "PCM16 buffers must have equal even byte length");
        return nullptr;
    }
    PyObject* out = PyBytes_FromStringAndSize(nullptr, view_a.len);
    if (out == nullptr) {
        PyBuffer_Release(&view_a);
        PyBuffer_Release(&view_b);
        return nullptr;
    }
    const auto sample_count = static_cast<std::size_t>(view_a.len / 2);
    const auto* a_ptr = static_cast<const std::int16_t*>(view_a.buf);
    const auto* b_ptr = static_cast<const std::int16_t*>(view_b.buf);
    auto* out_ptr = reinterpret_cast<std::int16_t*>(PyBytes_AS_STRING(out));

    Py_BEGIN_ALLOW_THREADS
    rtgcore::mix_pcm16(a_ptr, b_ptr, out_ptr, sample_count);
    Py_END_ALLOW_THREADS

    PyBuffer_Release(&view_a);
    PyBuffer_Release(&view_b);
    return out;
}

PyObject* py_compute_rms_level(PyObject* Py_UNUSED(self), PyObject* arg) {
    Py_buffer view;
    if (PyObject_GetBuffer(arg, &view, PyBUF_SIMPLE) != 0) {
        return nullptr;
    }
    if (view.len % 2 != 0) {
        PyBuffer_Release(&view);
        PyErr_SetString(PyExc_ValueError, "PCM16 buffer byte length must be even");
        return nullptr;
    }
    const auto sample_count = static_cast<std::size_t>(view.len / 2);
    const auto* in_ptr = static_cast<const std::int16_t*>(view.buf);
    double rms = 0.0;
    Py_BEGIN_ALLOW_THREADS
    rms = rtgcore::compute_rms_level(in_ptr, sample_count);
    Py_END_ALLOW_THREADS
    PyBuffer_Release(&view);
    return PyFloat_FromDouble(rms);
}

PyMethodDef module_methods[] = {
    {"version", py_version, METH_NOARGS, "Return RTgCore native engine version."},
    {"scale_pcm16_volume", py_scale_pcm16_volume, METH_VARARGS, "Scale PCM16 frame volume (0..200)."},
    {"mix_pcm16", py_mix_pcm16, METH_VARARGS, "Mix two equal-length PCM16 frames."},
    {"compute_rms_level", py_compute_rms_level, METH_O, "Compute normalized RMS level of PCM16 frame."},
    {nullptr, nullptr, 0, nullptr},
};

PyModuleDef rtgcore_module = {
    PyModuleDef_HEAD_INIT,
    "_rtgcore",
    "RTgCore C++17 native media processing extension for RTgCalls.",
    -1,
    module_methods,
};

}  // namespace

PyMODINIT_FUNC PyInit__rtgcore(void) {
    if (PyType_Ready(&RingBufferType) < 0) {
        return nullptr;
    }
    if (PyType_Ready(&VideoFrameBufferType) < 0) {
        return nullptr;
    }
    PyObject* module = PyModule_Create(&rtgcore_module);
    if (module == nullptr) {
        return nullptr;
    }
    Py_INCREF(&RingBufferType);
    if (PyModule_AddObject(module, "RingBuffer", reinterpret_cast<PyObject*>(&RingBufferType)) < 0) {
        Py_DECREF(&RingBufferType);
        Py_DECREF(module);
        return nullptr;
    }
    Py_INCREF(&VideoFrameBufferType);
    if (PyModule_AddObject(module, "VideoFrameBuffer", reinterpret_cast<PyObject*>(&VideoFrameBufferType)) < 0) {
        Py_DECREF(&VideoFrameBufferType);
        Py_DECREF(module);
        return nullptr;
    }
    return module;
}
