import argparse
import logging
import os
import re
from datetime import datetime

import piexif

img_filename_regex = re.compile(r'IMG-\d{8}-WA\d{4}\..+')
vid_filename_regex = re.compile(r'VID-\d{8}-WA\d{4}\..+')

img_filename_regex_OP = re.compile(r'^IMG_(\d{8})_(\d{6}).*?\..+')
vid_filename_regex_OP = re.compile(r'^VID_(\d{8})_(\d{6}).*?\..+')

filename_regex_samsung = re.compile(r'\d{8}_\d{6}\..+')


def get_datetime(filename, isWhatsAppFilename):

    if isWhatsAppFilename:
        date_str = filename.split('-')[1]
        time_format = '%Y%m%d'
    else:
        filenameExploded = re.split(r'[_\.]', filename)
        date_str = filenameExploded[1]+"_"+filenameExploded[2]
        time_format = '%Y%m%d_%H%M%S'

    return datetime.strptime(date_str, time_format)


def get_exif_datestr(filename, isWhatsAppFilename):
    return get_datetime(filename, isWhatsAppFilename).strftime("%Y:%m:%d %H:%M:%S")


def get_filepaths(path, recursive):
    all_filepaths = []
    if not recursive:
        abspath = os.path.abspath(path)
        all_filepaths += [(abspath, f) for f in os.listdir(abspath)
                          if os.path.isfile(os.path.join(abspath, f))]
    else:
        for dirpath, dirnames, filenames in os.walk(path):
            abspath = os.path.abspath(dirpath)
            all_filepaths += [(abspath, f) for f in filenames]
    return all_filepaths


def filter_filepaths(filepaths, allowed_ext):
    return [(fp, fn) for fp, fn in filepaths if os.path.splitext(fn)[-1] in allowed_ext]


def make_new_exif(filename, isWhatsAppFilename):
    exif_dict = {
        'Exif': {piexif.ExifIFD.DateTimeOriginal: get_exif_datestr(filename, isWhatsAppFilename)}}
    return piexif.dump(exif_dict)


def is_whatsapp_img(filename):
    return bool(img_filename_regex.match(filename))


def is_whatsapp_img_ONEPLUS_filename(filename):
    return bool(img_filename_regex_OP.match(filename))


def is_whatsapp_vid(filename):
    return bool(vid_filename_regex.match(filename))


def is_whatsapp_vid_ONEPLUS_filename(filename):
    return bool(vid_filename_regex_OP.match(filename))


def main(path, recursive, mod, force):
    logger.info('Validating arguments')
    if not os.path.exists(path):
        raise FileNotFoundError('Path specified does not exist')

    if not os.path.isdir(path):
        raise TypeError('Path specified is not a directory')

    logger.info('Listing files in target directory')
    filepaths = get_filepaths(path, recursive)
    # print(filepaths)
    logger.info(f'Total files: {len(filepaths)}')

    allowed_extensions = set(['.mp4', '.jpg', '.3gp', '.jpeg'])
    logger.info(f'Filtering for valid file extensions: {allowed_extensions}')
    filepaths = filter_filepaths(filepaths, allowed_ext=allowed_extensions)
    num_files = len(filepaths)
    logger.info(f'Valid files: {num_files}')

    logger.info('Begin processing files')
    abspath = os.path.abspath(path)
    progress_digits = len(str(num_files))
    abspath_len = len(abspath) + 1
    for i, (path, filename) in enumerate(filepaths):
        filepath = os.path.join(path, filename)
        isWhatsAppFilename = True
        isFileNameEligible = False
        logger.info(
            f'{i + 1:>{progress_digits}}/{num_files} - {filepath[abspath_len:]}')
        if filename.endswith('.mp4') or filename.endswith('.3gp'):
            if is_whatsapp_vid(filename):
                isFileNameEligible = True
            elif is_whatsapp_vid_ONEPLUS_filename(filename):
                logger.info('Filename scheme is from ONEPLUS phones, flag \'isWhatsAppFilename\' set to false.')
                isFileNameEligible = True
                isWhatsAppFilename = False

            if not isFileNameEligible:
              logger.warning('File is not a valid WhatsApp video, skipping')
              continue

            date = get_datetime(filename,isWhatsAppFilename)
            modTime = date.timestamp()
            os.utime(filepath, (modTime, modTime))

        elif filename.endswith('.jpg') or filename.endswith('.jpeg') or filename.endswith('.png'):
            if is_whatsapp_img(filename):
                isFileNameEligible = True
            elif is_whatsapp_img_ONEPLUS_filename(filename):
                logger.info('Filename scheme is from ONEPLUS phones, flag \'isWhatsAppFilename\' set to false.')
                isFileNameEligible = True
                isWhatsAppFilename = False

            if not isFileNameEligible:
                logger.warning('File is not a valid WhatsApp image, skipping')
                continue

            try:
                exif_dict = piexif.load(filepath)
                if exif_dict['Exif'].get(piexif.ExifIFD.DateTimeOriginal) and not force:
                    logger.info('Exif date already exists, skipping')
                    continue

                exif_dict['Exif'][piexif.ExifIFD.DateTimeOriginal] = get_exif_datestr(
                    filename, isWhatsAppFilename)
                exif_bytes = piexif.dump(exif_dict)
            except piexif.InvalidImageDataError:
                logger.warning(f'Invalid image data, skipping')
                continue
            except ValueError:
                logger.warning(f'Invalid exif, overwriting with new exif')
                make_new_exif(filename, isWhatsAppFilename)
            piexif.insert(exif_bytes, filepath)
            if mod:
                date = get_datetime(filename, isWhatsAppFilename)
                modTime = date.timestamp()
                os.utime(filepath, (modTime, modTime))

    logger.info('Finished processing files')


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description=('Restore discarded Exif date information in WhatsApp media based on the filename. '
                     'For videos, only the created and modified dates are set.'))
    parser.add_argument('path', type=str, help='Path to WhatsApp media folder')
    parser.add_argument('-r', '--recursive', default=False,
                        action='store_true', help='Recursively process media')
    parser.add_argument('-m', '--mod', default=False,
                        action='store_true', help='Set file created/modified date on top of exif for images')
    parser.add_argument('-f', '--force', default=False,
                        action='store_true', help='Overwrite existing exif date')
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO, format='%(asctime)s %(name)s %(levelname)s: %(message)s')
    logger = logging.getLogger('restore-exif')

    main(args.path, recursive=args.recursive, mod=args.mod, force=args.force)
