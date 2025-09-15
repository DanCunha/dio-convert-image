#!/usr/bin/env python3
"""
convert_bmp_no_lib.py

Converte BMP 24-bit (uncompressed) para:
 - grayscale (tons de cinza)
 - binary (preto e branco) usando Otsu

Uso:
    python convert_bmp_no_lib.py entrada.bmp saida_gray.bmp saida_binary.bmp
"""

import sys
import struct

def read_bmp_24bit(path):
    with open(path, "rb") as f:
        bfType = f.read(2)
        if bfType != b'BM':
            raise ValueError("Não é um arquivo BMP válido (esperado 'BM').")

        header = f.read(12)  # rest of BITMAPFILEHEADER + start of BITMAPINFOHEADER
        # Rewind to read full headers easier:
        f.seek(0)
        file_header = f.read(14)
        info_header = f.read(40)

        # Unpack headers (little-endian)
        bfType, bfSize, bfReserved1, bfReserved2, bfOffBits = struct.unpack('<2sIHHI', file_header)
        biSize, biWidth, biHeight, biPlanes, biBitCount, biCompression, biSizeImage, \
            biXPelsPerMeter, biYPelsPerMeter, biClrUsed, biClrImportant = struct.unpack('<IIIHHIIIIII', info_header)

        if biBitCount != 24:
            raise ValueError("Este script suporta apenas BMP 24-bit (biBitCount=24).")

        if biCompression != 0:
            raise ValueError("Este script suporta apenas BMP não comprimido (BI_RGB).")

        width = biWidth
        height = biHeight
        # BMP stores rows bottom-to-top when height > 0
        bottom_up = True
        if height < 0:
            bottom_up = False
            height = -height

        # Move to pixel data
        f.seek(bfOffBits)
        # Each row padded to multiple of 4 bytes
        row_padded = (width * 3 + 3) & ~3
        pixels = []
        for row in range(height):
            row_data = f.read(row_padded)
            row_pixels = []
            for x in range(width):
                i = x*3
                b = row_data[i]
                g = row_data[i+1]
                r = row_data[i+2]
                row_pixels.append((r, g, b))
            pixels.append(row_pixels)

        if bottom_up:
            pixels.reverse()  # convert to top-to-bottom order

        # return header info needed to write back
        headers = {
            'file_header': file_header,
            'info_header': info_header,
            'bfOffBits': bfOffBits,
            'width': width,
            'height': height,
            'row_padded': row_padded,
            'bottom_up': bottom_up
        }
        return pixels, headers

def write_bmp_24bit(path, pixels, headers):
    width = headers['width']
    height = headers['height']
    bottom_up = headers['bottom_up']

    # prepare pixel bytes with padding
    row_padded = (width * 3 + 3) & ~3
    pixel_bytes = bytearray()

    rows = pixels.copy()
    if bottom_up:
        rows = list(reversed(rows))

    for row in rows:
        row_buf = bytearray()
        for (r,g,b) in row:
            row_buf += bytes((b, g, r))
        # padding
        padding_len = row_padded - width * 3
        if padding_len:
            row_buf += b'\x00' * padding_len
        pixel_bytes += row_buf

    # update sizes in headers
    # file size = 14 + 40 + pixel bytes
    bfSize = 14 + 40 + len(pixel_bytes)
    bfOffBits = 14 + 40
    biSizeImage = len(pixel_bytes)

    # Rebuild headers
    file_header = struct.pack('<2sIHHI', b'BM', bfSize, 0, 0, bfOffBits)
    biSize = 40
    biWidth = width
    biHeight = -height if not bottom_up else height  # preserve original orientation
    biPlanes = 1
    biBitCount = 24
    biCompression = 0
    biXPelsPerMeter = 0
    biYPelsPerMeter = 0
    biClrUsed = 0
    biClrImportant = 0

    info_header = struct.pack('<IIIHHIIIIII',
                              biSize, biWidth, biHeight, biPlanes, biBitCount,
                              biCompression, biSizeImage, biXPelsPerMeter, biYPelsPerMeter,
                              biClrUsed, biClrImportant)

    with open(path, "wb") as f:
        f.write(file_header)
        f.write(info_header)
        f.write(pixel_bytes)

def rgb_to_grayscale(pixels):
    # pixels: list[rows] each row list of (r,g,b)
    height = len(pixels)
    width = len(pixels[0])
    gray_pixels = []
    for y in range(height):
        row = []
        for x in range(width):
            r,g,b = pixels[y][x]
            # luminance formula (ITU-R BT.601)
            lum = int(round(0.299*r + 0.587*g + 0.114*b))
            row.append((lum, lum, lum))
        gray_pixels.append(row)
    return gray_pixels

def otsu_threshold(gray_pixels):
    # flatten to grayscale values 0..255
    vals = [pixel[0] for row in gray_pixels for pixel in row]
    total = len(vals)
    if total == 0:
        return 128
    hist = [0]*256
    for v in vals:
        hist[v] += 1

    sum_total = sum(i * hist[i] for i in range(256))
    sumB = 0
    wB = 0
    max_var = 0.0
    threshold = 0
    for t in range(256):
        wB += hist[t]
        if wB == 0:
            continue
        wF = total - wB
        if wF == 0:
            break
        sumB += t * hist[t]
        mB = sumB / wB
        mF = (sum_total - sumB) / wF
        # Between class variance
        varBetween = wB * wF * (mB - mF) * (mB - mF)
        if varBetween > max_var:
            max_var = varBetween
            threshold = t
    return threshold

def binarize(gray_pixels, threshold=None):
    if threshold is None:
        threshold = otsu_threshold(gray_pixels)
    height = len(gray_pixels)
    width = len(gray_pixels[0])
    bin_pixels = []
    for y in range(height):
        row = []
        for x in range(width):
            lum = gray_pixels[y][x][0]
            if lum > threshold:
                row.append((255,255,255))
            else:
                row.append((0,0,0))
        bin_pixels.append(row)
    return bin_pixels, threshold

def main():
    if len(sys.argv) < 4:
        print("Uso: python convert_bmp_no_lib.py entrada.bmp saida_gray.bmp saida_binary.bmp")
        sys.exit(1)

    entrada = sys.argv[1]
    saida_gray = sys.argv[2]
    saida_bin = sys.argv[3]

    print("Lendo:", entrada)
    pixels, headers = read_bmp_24bit(entrada)
    print("Dimensões: {}x{}".format(headers['width'], headers['height']))

    print("Convertendo para tons de cinza...")
    gray = rgb_to_grayscale(pixels)
    write_bmp_24bit(saida_gray, gray, headers)
    print("Gravado:", saida_gray)

    print("Calculando limiar (Otsu) e binarizando...")
    bin_pixels, thresh = binarize(gray, None)
    write_bmp_24bit(saida_bin, bin_pixels, headers)
    print("Gravado:", saida_bin, " (threshold Otsu =", thresh, ")")

if __name__ == "__main__":
    main()
